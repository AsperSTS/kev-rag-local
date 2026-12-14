"""Backend HTTP y UI minima del asistente.

    python rag/server.py                 # detecta el equipo y abre en 127.0.0.1:8765
    python rag/server.py --puerto 9000
    python rag/server.py --reconfig      # vuelve a detectar el hardware
    python rag/server.py --sin-llm       # solo enrutado y recuperacion, para ver la UI

El modelo se carga en segundo plano. Mientras tanto /api/estado dice en que paso va
y la pagina muestra la barra de arranque. Una pregunta a la vez: el lock evita dos
generaciones simultaneas en 16 GB.

Endpoints:

    GET  /                  la pagina
    GET  /api/estado        plan detectado, paso del arranque, modelos cargados
    POST /api/preguntar     {"pregunta": "...", "herramienta": null, "params": null}
    GET  /api/archivo       ?ruta=rag/data/salida/precios.png
"""

import argparse
import asyncio
import base64
import binascii
import json
import os
import queue
import re
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kev"))
sys.path.insert(0, str(HERE))

import backends  # noqa: E402
import catalogo  # noqa: E402
import config  # noqa: E402
import entorno  # noqa: E402,F401  fija HF_HOME antes de cargar modelos
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import asistente as A  # noqa: E402
import herramientas as H  # noqa: E402
import rag as R  # noqa: E402

WEB = HERE / "web"
BLOQUEO = threading.Lock()
SISTEMA_PARAMS = ("Extraes parametros para una herramienta. Respondes solo con un objeto "
                  "JSON valido, sin texto antes ni despues, sin markdown.")
ANIO = re.compile(r"\b(19|20)\d{2}\b")
NUMERO = re.compile(r"\d|\b(un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
                    r"once|doce|quince|veinte|treinta|cincuenta|cien|ciento|"
                    r"doscientos|trescientos|cuatrocientos|quinientos|mil)\b", re.I)
CONTINUACION = re.compile(r"^(y|e|tambien|ahora|entonces|ok|oye)\b")
SESIONES: dict[str, dict] = {}
SESION_TTL = 3600
MAX_SESIONES = 200
ESTADO: dict[str, Any] = {"listo": False, "paso": "iniciando", "error": None,
                          "plan": None, "segundos": 0.0}
CONTEXTO: dict[str, Any] = {"server": None, "retriever": None, "sin_llm": False}
TRABAJO = {"pregunta": False}
VISUAL: dict[str, Any] = {"estado": "apagado", "error": None, "n": 0, "encoder": None}


def calentar_visual():
    """Carga el encoder y construye el indice en segundo plano. No bloquea el chat."""
    VISUAL["estado"] = "cargando"
    try:
        from visual import consulta as V
        idx = V._indice()
        VISUAL.update(estado="listo", n=len(idx), encoder=idx.nombre_encoder, error=None)
        print(f"  indice visual: {len(idx)} productos", flush=True)
    except Exception as e:
        VISUAL.update(estado="error", error=str(e))
        print(f"  indice visual: {e}", flush=True)


def paso(texto):
    ESTADO["paso"] = texto
    ESTADO["segundos"] = round(time.time() - ESTADO["inicio"], 1)
    print(f"  {texto} ({ESTADO['segundos']} s)", flush=True)


def preparar():
    """Arranque en frio: detectar, indice, Kev y modelo. Todo en un hilo."""
    ESTADO["inicio"] = time.time()
    try:
        plan = config.cargar()
        ESTADO["plan"] = config.resumen(plan)
        os.environ.setdefault("EMB_DEVICE", plan["embeddings"]["device"])
        paso("indice de politicas")
        CONTEXTO["retriever"] = R.Retriever(R.load_corpus())
        threading.Thread(target=calentar_visual, name="visual", daemon=True).start()

        if not CONTEXTO["sin_llm"]:
            paso("enrutador Kev")
            CONTEXTO["server"], _ = R.load_kev(R.KEV)

        if CONTEXTO["sin_llm"]:
            paso("modo sin modelo")
        else:
            paso(f"modelo {plan['chat']['modelo'].split('/')[-1]}")
            backends.caliente()

        ESTADO.update(listo=True, paso="listo", segundos=round(time.time() - ESTADO["inicio"], 1))
        print("  listo\n", flush=True)
    except Exception as e:
        ESTADO.update(error=str(e), paso="error", segundos=round(time.time() - ESTADO["inicio"], 1))
        print(f"  error: {e}\n", flush=True)


# ---------------------------------------------------------------------------
# Flujo de una pregunta
# ---------------------------------------------------------------------------

def _json_de(texto):
    """Primer objeto JSON de la respuesta. None si no hay."""
    for bloque in re.findall(r"\{.*?\}", texto, flags=re.S):
        try:
            datos = json.loads(bloque)
            if isinstance(datos, dict):
                return datos
        except json.JSONDecodeError:
            continue
    return None


def _sin_anios_inventados(pregunta, params):
    if params and "anio_a" in params and not ANIO.search(pregunta):
        params["anio_a"] = params["anio_b"] = None
    if params and params.get("cantidad") is not None and not NUMERO.search(pregunta):
        params["cantidad"] = None
    return params


def _menciona(pregunta, producto):
    """La pregunta trae el producto? Evita que el ejemplo del prompt se cuele."""
    texto = H._norm(pregunta)
    return any(t in texto for t in H._norm(producto).split() if len(t) >= 3)


# ---------------------------------------------------------------------------
# Sesion: seguimientos del tipo "y en el sur?" o "y de 200?"
# ---------------------------------------------------------------------------

def _continuacion(pregunta):
    """La pregunta empieza como continuacion de la anterior."""
    return bool(CONTINUACION.match(H._norm(pregunta)))


SENALES = {
    "precio": re.compile(r"\b(precio|precios|cuesta|cuestan|sale|mayoreo)\b"),
    "existencia": re.compile(r"\b(hay|existencia|existencias|queda|quedan|cuantos|cuantas)\b"),
    "comparativa": re.compile(r"\b(venta|ventas|vend|vendimos|margen|trimestre|mes|compar|contra)\b"
                              r"|\b(este|ese|el) ano\b|\bano pasado\b"),
}


def _senal(pregunta):
    """Herramientas que la propia pregunta nombra. Vacio si es puro seguimiento."""
    texto = H._norm(pregunta)
    return [nombre for nombre, patron in SENALES.items() if patron.search(texto)]


def _herramienta_continuacion(pregunta, anterior):
    """Para 'y en el sur?' se queda la herramienta anterior; para 'y cuanto cuesta?'
    cambia solo si la pregunta trae una senal clara de otra herramienta."""
    previa = anterior.get("herramienta")
    senales = _senal(pregunta)
    if senales and previa not in senales:
        return senales[0]
    return previa


def _sesion(sid):
    """Ultimo turno de la sesion, o None. Poda por tiempo y por cantidad."""
    if not sid:
        return None
    ahora = time.time()
    for clave in [k for k, v in SESIONES.items() if ahora - v["ts"] > SESION_TTL]:
        SESIONES.pop(clave, None)
    return SESIONES.get(sid)


def _recordar(sid, herramienta, params, pregunta):
    if not sid:
        return
    if len(SESIONES) >= MAX_SESIONES:
        viejo = min(SESIONES, key=lambda k: SESIONES[k]["ts"])
        SESIONES.pop(viejo, None)
    SESIONES[sid] = {"herramienta": herramienta, "params": dict(params or {}),
                     "pregunta": pregunta, "ts": time.time()}


def _heredar(pregunta, herramienta, params, anterior):
    """Completa lo que la pregunta eliptica no trae, sin pisar lo que si trae."""
    if not anterior or not _continuacion(pregunta):
        return params
    previos = anterior.get("params") or {}
    producto = params.get("producto")
    if previos.get("producto") and herramienta in ("precio", "existencia", "comparativa"):
        if not producto or not _menciona(pregunta, producto):
            params["producto"] = previos["producto"]

    if herramienta == "existencia":
        for almacen in H.ALMACENES:
            if re.search(rf"\b{re.escape(almacen)}\b", H._norm(pregunta)):
                params["almacen"] = almacen
                break
        if not params.get("almacen") and previos.get("almacen"):
            params["almacen"] = previos["almacen"]

    if herramienta == "comparativa" and not params.get("producto") and previos.get("producto"):
        params["producto"] = previos["producto"]
    if herramienta == "comparativa" and not params.get("metrica") and previos.get("metrica"):
        params["metrica"] = previos["metrica"]
    return params


def _extraer(herramienta, pregunta, pista=None):
    instruccion = H.prompt_parametros(herramienta, pregunta, A.HOY)
    if pista:
        instruccion += f"\n\nTu respuesta anterior no sirvio: {pista}"
    mensajes = [
        {"role": "system", "content": SISTEMA_PARAMS},
        {"role": "user", "content": instruccion + "\n\nResponde solo el objeto JSON, sin markdown."},
    ]
    texto = backends.chat(mensajes, max_tokens=200)
    params = _json_de(texto)
    if params is None:
        return None, "no devolvio JSON"
    return H.validar(herramienta, _sin_anios_inventados(pregunta, params))


def _politica(pregunta, previa=None, avisar=None):
    avisar = avisar or (lambda *_a, **_k: None)
    retriever = CONTEXTO["retriever"]
    busqueda = f"{previa} {pregunta}" if previa else pregunta
    avisar("documentos", "Buscando en los documentos internos")
    hits = retriever.search(busqueda, k=3)
    fragmentos = [c for _, c in hits]
    contexto = "\n\n".join(
        f"[{i}] ({c['area']}) {c['title']}\n{c['text']}" for i, c in enumerate(fragmentos, 1))
    registro = {"fragmentos": [{"titulo": c["title"], "area": c["area"],
                                "score": round(s, 3)} for s, c in hits]}
    if CONTEXTO["sin_llm"]:
        avisar("redaccion", "Armando la respuesta")
        eventos = [{"tipo": "texto",
                    "texto": "Fragmentos: " + ", ".join(c["title"] for c in fragmentos)}]
    else:
        antes = f"Pregunta anterior: {previa}\n" if previa else ""
        mensajes = [
            {"role": "system", "content": R.SYSTEM},
            {"role": "user", "content": f"Fragmentos:\n{contexto}\n\n{antes}Pregunta: {pregunta}"},
        ]
        avisar("redaccion", "Redactando la respuesta")
        eventos = [{"tipo": "texto", "texto": backends.chat(mensajes, max_tokens=320)}]

    if fragmentos:
        eventos.append({"tipo": "fuente",
                        "texto": ", ".join(c["title"] for c in fragmentos)})
        for c in fragmentos:
            if c.get("imagen"):
                eventos.append({"tipo": "imagen", "archivo": c["imagen"],
                                "titulo": c["title"], "alt": c["title"]})
    return registro, eventos


def resolver(pregunta, herramienta=None, params=None, sesion=None, progreso=None):
    """Kev elige, el modelo llena parametros, el codigo responde. Devuelve eventos."""
    avisar = progreso or (lambda *_a, **_k: None)
    t0 = time.time()
    body_tool = herramienta
    anterior = _sesion(sesion)
    if CONTEXTO["sin_llm"] and not herramienta:
        herramienta, params = "politica", None

    if herramienta:
        probs, ms_ruta = {}, 0.0
        avisar("herramienta", _etiqueta(herramienta), herramienta)
    elif anterior and _continuacion(pregunta):
        avisar("ruta", "Retomando la pregunta anterior")
        herramienta, probs, ms_ruta = _herramienta_continuacion(pregunta, anterior), {}, 0.0
        avisar("herramienta", _etiqueta(herramienta), herramienta)
    else:
        avisar("ruta", "Buscando la herramienta")
        herramienta, probs, ms_ruta = A.elegir_herramienta(CONTEXTO["server"], pregunta)
        avisar("herramienta", _etiqueta(herramienta), herramienta)

    meta = {"herramienta": herramienta,
            "probabilidades": {k: round(v, 3) for k, v in probs.items()},
            "ms_enrutado": round(ms_ruta)}

    if not body_tool:
        avisar("dominio", "Revisando si la pregunta aplica")
        aviso = H.revisar_dominio(herramienta, pregunta)
        if aviso:
            meta["error"] = "fuera de dominio"
            meta["ms_total"] = round((time.time() - t0) * 1000)
            return [{"tipo": "aclaracion", "texto": aviso}], meta

    if herramienta == "politica":
        previa = None
        if anterior and anterior.get("herramienta") == "politica" and _continuacion(pregunta):
            previa = anterior.get("pregunta")
        registro, eventos = _politica(pregunta, previa, avisar)
        meta.update(registro)
        meta["ms_total"] = round((time.time() - t0) * 1000)
        _recordar(sesion, "politica", {}, pregunta)
        return eventos, meta

    if params is not None:
        limpio, error = H.validar(herramienta, params)
    else:
        avisar("parametros", "Entendiendo la pregunta")
        t = time.time()
        limpio, error = _extraer(herramienta, pregunta)
        if error:
            avisar("parametros", "Releyendo la pregunta")
            limpio, error = _extraer(herramienta, pregunta, pista=error)
        meta["ms_parametros"] = round((time.time() - t) * 1000)

    if error:
        meta["error"] = error
        meta["ms_total"] = round((time.time() - t0) * 1000)
        return [{"tipo": "aclaracion",
                 "texto": f"No pude leer los parámetros ({error}). Pregunta de otra forma."}], meta

    limpio = _heredar(pregunta, herramienta, limpio, anterior)
    if limpio.get("producto"):
        limpio["producto"] = H.canonico(limpio["producto"]) or limpio["producto"]
    meta["params"] = limpio

    avisar("datos", "Consultando la base")
    resultado = H.ejecutar(herramienta, limpio)
    meta["ms_total"] = round((time.time() - t0) * 1000)
    if resultado["error"] == "aclaracion":
        avisar("redaccion", "Armando la respuesta")
        eventos = [{"tipo": "aclaracion", "texto": resultado["resumen"]}]
        if resultado.get("tabla"):
            eventos.append({"tipo": "tabla", **resultado["tabla"]})
        return eventos, meta
    if not resultado["error"]:
        _recordar(sesion, herramienta, limpio, pregunta)

    if resultado.get("grafica"):
        avisar("grafica", "Preparando la gráfica")
    avisar("redaccion", "Redactando la respuesta")
    eventos = A.eventos_de(resultado)
    if resultado.get("imagen"):
        eventos.append({"tipo": "imagen", **resultado["imagen"]})
    return eventos, meta


ETIQUETAS = {"existencia": "Existencias", "precio": "Precios",
             "comparativa": "Ventas comparadas", "vacaciones": "Vacaciones",
             "politica": "Políticas"}


def _etiqueta(herramienta):
    return "Herramienta: " + ETIQUETAS.get(herramienta, herramienta)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

class Pregunta(BaseModel):
    pregunta: str
    herramienta: Optional[str] = None
    params: Optional[dict] = None
    sesion: Optional[str] = None


class Foto(BaseModel):
    imagen: str
    sesion: Optional[str] = None
    k: int = 5


@asynccontextmanager
async def lifespan(_app):
    ESTADO["inicio"] = time.time()
    threading.Thread(target=preparar, name="arranque", daemon=True).start()
    yield


app = FastAPI(title="Asistente RAG", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def revalida_estaticos(request, call_next):
    respuesta = await call_next(request)
    if request.url.path.startswith("/static/"):
        respuesta.headers["Cache-Control"] = "no-cache"
    return respuesta


@app.get("/")
def portada():
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/estado")
def estado():
    return {
        "listo": ESTADO["listo"], "paso": ESTADO["paso"], "error": ESTADO["error"],
        "segundos": ESTADO["segundos"], "resumen": ESTADO["plan"],
        "backend": backends.estado(), "ocupado": TRABAJO["pregunta"],
        "sin_llm": CONTEXTO["sin_llm"], "visual": VISUAL,
    }


@app.post("/api/preguntar")
async def preguntar(body: Pregunta):
    if not ESTADO["listo"]:
        raise HTTPException(503, f"arrancando: {ESTADO['paso']}")
    if not body.pregunta.strip():
        raise HTTPException(400, "pregunta vacia")
    if CONTEXTO["sin_llm"] and not body.herramienta:
        body.herramienta, body.params = "politica", None

    def correr():
        with BLOQUEO:
            TRABAJO["pregunta"] = True
            try:
                return resolver(body.pregunta.strip(), body.herramienta, body.params,
                                body.sesion)
            finally:
                TRABAJO["pregunta"] = False

    try:
        eventos, meta = await asyncio.to_thread(correr)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    return {"pregunta": body.pregunta, "eventos": eventos, "meta": meta}


@app.post("/api/preguntar/flujo")
async def preguntar_flujo(body: Pregunta):
    """Misma respuesta que /api/preguntar, pero cuenta el proceso mientras corre.

    Server-Sent Events: primero varios {"tipo": "paso"} y al final {"tipo": "fin"}
    con los eventos y la meta de siempre. El cliente pinta los pasos.
    """
    if not ESTADO["listo"]:
        raise HTTPException(503, f"arrancando: {ESTADO['paso']}")
    if not body.pregunta.strip():
        raise HTTPException(400, "pregunta vacia")
    if CONTEXTO["sin_llm"] and not body.herramienta:
        body.herramienta, body.params = "politica", None

    cola: queue.Queue = queue.Queue()

    def avisar(clave, texto, detalle=None):
        cola.put({"tipo": "paso", "clave": clave, "texto": texto, "detalle": detalle})

    def correr():
        with BLOQUEO:
            TRABAJO["pregunta"] = True
            try:
                eventos, meta = resolver(body.pregunta.strip(), body.herramienta,
                                          body.params, body.sesion, progreso=avisar)
                cola.put({"tipo": "fin", "pregunta": body.pregunta,
                          "eventos": eventos, "meta": meta})
            except Exception as e:  # el error viaja por el flujo, no como 500
                cola.put({"tipo": "error", "detalle": str(e)})
            finally:
                TRABAJO["pregunta"] = False

    threading.Thread(target=correr, name="pregunta", daemon=True).start()

    def flujo():
        yield ": abierto\n\n"
        while True:
            try:
                evento = cola.get(timeout=10)
            except queue.Empty:
                yield ": latido\n\n"
                continue
            yield "data: " + json.dumps(evento, ensure_ascii=False) + "\n\n"
            if evento["tipo"] in ("fin", "error"):
                break

    return StreamingResponse(flujo(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store",
                                      "X-Accel-Buffering": "no"})


@app.get("/api/archivo")
def archivo(ruta: str):
    """Sirve solo imagenes que vivan dentro del proyecto o del catalogo."""
    return FileResponse(ruta_imagen(ruta))


MAX_FOTO = 14 * 1024 * 1024
RAICES = [HERE.resolve(), catalogo.DIR]


def _dentro(p, raiz):
    try:
        p.relative_to(raiz)
        return True
    except ValueError:
        return False


def _decodificar(imagen):
    """dataURL o base64 crudo. Devuelve bytes o lanza 400."""
    if imagen.startswith("data:"):
        imagen = imagen.split(",", 1)[-1]
    try:
        crudo = base64.b64decode(imagen, validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(400, "imagen no es base64 valido") from e
    if len(crudo) > MAX_FOTO:
        raise HTTPException(413, "imagen demasiado grande")
    return crudo


@app.post("/api/imagen")
async def imagen(body: Foto):
    """Una foto entra, candidatos salen. El usuario confirma en la UI."""
    if not ESTADO["listo"]:
        raise HTTPException(503, f"arrancando: {ESTADO['paso']}")
    if VISUAL["estado"] == "error":
        raise HTTPException(503, f"indice visual: {VISUAL['error']}")

    import io

    from PIL import Image

    crudo = _decodificar(body.imagen)
    carpeta = HERE / "data" / "consultas"
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = uuid.uuid4().hex
    destino = carpeta / f"{nombre}.jpg"
    limpia = carpeta / f"{nombre}-limpia.png"
    try:
        foto = Image.open(io.BytesIO(crudo))
        foto.load()
        if foto.width * foto.height > 30_000_000:
            raise HTTPException(413, "imagen muy grande")
        foto.convert("RGB").save(destino, "JPEG", quality=92)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(415, "no es una imagen legible") from e

    from visual import consulta as V

    try:
        resultado = await asyncio.to_thread(V.identificar, destino, body.k, limpia)
    except Exception as e:
        raise HTTPException(500, f"busqueda visual: {e}") from e
    resultado["foto"] = str(destino)
    resultado["limpia"] = str(limpia)
    return resultado


def ruta_imagen(ruta):
    """Valida y resuelve una ruta de imagen. Lanza HTTPException si no sirve."""
    p = Path(ruta)
    if not p.is_absolute():
        candidatos = [HERE / p, HERE.parent / p, catalogo.DIR / p]
        p = next((c for c in candidatos if c.exists()), HERE / p)
    try:
        p = p.resolve()
        if not any(_dentro(p, raiz) for raiz in RAICES):
            raise ValueError("fuera")
    except (ValueError, OSError):
        raise HTTPException(403, "ruta fuera del proyecto")
    if p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        raise HTTPException(415, "no es una imagen")
    if not p.is_file():
        raise HTTPException(404, "no existe")
    return p


def main():
    ap = argparse.ArgumentParser(description="Backend y UI del asistente.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--reconfig", action="store_true", help="vuelve a detectar el hardware")
    ap.add_argument("--sin-llm", action="store_true", help="no carga el modelo de texto")
    ap.add_argument("--abrir", action="store_true", help="abre la pagina en el navegador")
    args = ap.parse_args()

    if args.reconfig:
        config.cargar(forzar=True)
    CONTEXTO["sin_llm"] = args.sin_llm
    print(f"\n  asistente en http://{args.host}:{args.puerto}\n", flush=True)
    if args.abrir:
        import webbrowser
        webbrowser.open(f"http://{args.host}:{args.puerto}")

    import uvicorn
    uvicorn.run(app, host=args.host, port=args.puerto, log_level="warning")


if __name__ == "__main__":
    main()
