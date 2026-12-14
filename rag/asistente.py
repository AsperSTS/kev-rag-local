"""Asistente: Kev elige la herramienta, el modelo llena parametros, el codigo responde.

    python rag/asistente.py "cuanto cable calibre 12 hay en el norte?"
    python rag/asistente.py "como nos fue este anio contra el anterior?"
    python rag/asistente.py --no-llm "..."     # solo enrutado, sin el modelo de 6 GB
    python rag/asistente.py --lote preguntas.txt --json salida.json

Reparto de responsabilidades:
    Kev          elige la herramienta entre las del catalogo (eleccion, no texto)
    Qwen         escribe el JSON de parametros. Nada mas. No calcula ni consulta
    herramientas ejecutan SQL fijo y dibujan
    este archivo imprime los eventos en orden

Si el modelo devuelve parametros que no validan, se le pide una correccion una vez.
Si la herramienta no entiende el producto, devuelve la duda en vez de adivinar.
"""

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kev"))
sys.path.insert(0, str(HERE))

import rag as R  # noqa: E402
import herramientas as H  # noqa: E402

HOY = date.today().isoformat()
ANIO = re.compile(r"\b(19|20)\d{2}\b")


# ---------------------------------------------------------------------------
# Extraccion de parametros
# ---------------------------------------------------------------------------

def ajustar_anios(pregunta, params):
    """Los anios que inventa el modelo cuando la pregunta no los dice se borran.

    "como nos fue este anio" no trae numero y el modelo contestaba 2025 contra 2024.
    Sin anios, la herramienta usa los dos ultimos con datos, que es lo que el usuario
    quiso decir. Si la pregunta menciona un anio, se respeta lo extraido.
    """
    if params and "anio_a" in params and not ANIO.search(pregunta):
        params["anio_a"] = params["anio_b"] = None
    return params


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


def extraer_params(model, tok, herramienta, pregunta, reintento=None):
    """Pide al modelo el JSON de parametros. Devuelve (params, error, texto crudo)."""
    instruccion = H.prompt_parametros(herramienta, pregunta, HOY)
    if reintento:
        instruccion += f"\nTu respuesta anterior no sirvio: {reintento}"
    try:
        prompt = tok.apply_chat_template(
            [{"role": "user", "content": instruccion}],
            add_generation_prompt=True, tokenize=False, enable_thinking=False)
    except TypeError:  # plantillas sin el parametro
        prompt = tok.apply_chat_template(
            [{"role": "user", "content": instruccion}],
            add_generation_prompt=True, tokenize=False)

    # Se arranca el JSON en el prompt: asi el modelo no gasta tokens pensando.
    stats = R.generate(model, tok, prompt + '{"', max_tokens=120, imprimir=False)
    crudo = '{"' + stats["text"]
    params = _json_de(crudo)
    if params is None:
        return None, "no devolvio JSON", crudo
    limpio, error = H.validar(herramienta, ajustar_anios(pregunta, params))
    return (limpio, None, crudo) if not error else (None, error, crudo)


# ---------------------------------------------------------------------------
# Eventos
# ---------------------------------------------------------------------------

def _tabla_texto(columnas, filas):
    """Tabla alineada en texto plano."""
    datos = [[columnas[i]] + [str(f[i]) for f in filas] for i in range(len(columnas))]
    anchos = [max(len(celda) for celda in columna) for columna in datos]
    renglones = ["  " + "  ".join(str(fila[i]).ljust(anchos[i]) for i in range(len(columnas)))
                 for fila in [columnas] + filas]
    return renglones[0] + "\n  " + "  ".join("-" * a for a in anchos) + "\n" + "\n".join(renglones[1:])


def imprimir(eventos):
    for evento in eventos:
        tipo = evento["tipo"]
        if tipo == "tabla":
            print("\n" + _tabla_texto(evento["columnas"], evento["filas"]))
        elif tipo == "grafica":
            print(f"\n  grafica: {evento['archivo']}")
        elif tipo == "fuente":
            print(f"  fuente:  {evento['texto']}")
        else:  # texto y aclaracion
            print(f"\n{H.texto_plano(evento['texto'])}")


def eventos_de(resultado):
    """Un resultado de herramienta convertido en eventos para el cliente."""
    eventos = [{"tipo": "texto", "texto": resultado["resumen"]}]
    if resultado.get("tabla"):
        eventos.append({"tipo": "tabla", **resultado["tabla"]})
    if resultado.get("grafica"):
        eventos.append({"tipo": "grafica", **resultado["grafica"]})
    if resultado.get("fuente"):
        eventos.append({"tipo": "fuente", "texto": resultado["fuente"]})
    return eventos


# ---------------------------------------------------------------------------
# Flujo
# ---------------------------------------------------------------------------

def elegir_herramienta(server, pregunta):
    """Kev devuelve la herramienta y sus probabilidades."""
    from kev.api import SystemOneRequest

    t = time.time()
    body = server.answer(SystemOneRequest(model="kev-latest", state=pregunta, questions={
        "herramienta": {"type": "choice",
                        "instructions": "Que herramienta debe responder esta pregunta?",
                        "criteria": H.criterios_para_router()}}))
    respuesta = body["answers"]["herramienta"]
    elegida = H.redirigir(respuesta["choice"], pregunta)
    return elegida, respuesta["probabilities"], (time.time() - t) * 1000


def asistir(pregunta, contexto, args):
    """Una pregunta completa. Devuelve el registro y los eventos."""
    registro = {"pregunta": pregunta, "herramienta": None, "params": None,
                "resultado": None, "error": None}

    if args.herramienta:
        herramienta, probs, ms = args.herramienta, {}, 0.0
    else:
        herramienta, probs, ms = elegir_herramienta(contexto["server"], pregunta)
        print(f"\nherramienta elegida por Kev en {ms:.0f} ms")
        for nombre, p in sorted(probs.items(), key=lambda kv: -kv[1]):
            print(f"  {p:5.1%} {R.bar(p)} {nombre}{'  <--' if nombre == herramienta else ''}")

    registro.update(herramienta=herramienta, ms_enrutado=round(ms),
                    probabilidades={k: round(v, 3) for k, v in probs.items()})

    if not args.herramienta:
        aviso = H.revisar_dominio(herramienta, pregunta)
        if aviso:
            registro["error"] = "fuera de dominio"
            return registro, [{"tipo": "aclaracion", "texto": aviso}]

    if herramienta == "politica":
        return _politica(pregunta, registro, contexto, args)

    # Parametros: fijos por CLI, si no los escribe el modelo.
    crudo = ""
    if args.params:
        limpio, error = H.validar(herramienta, json.loads(args.params))
    elif contexto["model"] is None:
        return registro, [{"tipo": "texto", "texto": "sin modelo: pasa --params o quita --no-llm"}]
    else:
        t = time.time()
        limpio, error, crudo = extraer_params(contexto["model"], contexto["tok"],
                                              herramienta, pregunta)
        if error:  # un reintento con el error como pista
            limpio, error, crudo = extraer_params(contexto["model"], contexto["tok"],
                                                  herramienta, pregunta, reintento=error)
        registro["ms_parametros"] = round((time.time() - t) * 1000)
    if args.debug:
        print(f"\nparametros crudos: {crudo.strip()[:300]}")

    if error:
        registro["error"] = f"parametros: {error}"
        return registro, [{"tipo": "aclaracion",
                           "texto": f"No pude leer los parámetros ({error}). Pregunta de otra forma."}]

    # El producto se guarda canonico: "martillos" -> "martillo de una libra".
    if limpio.get("producto"):
        limpio["producto"] = H.canonico(limpio["producto"]) or limpio["producto"]
    registro["params"] = limpio

    resultado = H.ejecutar(herramienta, limpio)
    registro.update(resultado=resultado, error=resultado["error"])
    if resultado["error"] == "aclaracion":
        eventos = [{"tipo": "aclaracion", "texto": resultado["resumen"]}]
        if resultado.get("tabla"):
            eventos.append({"tipo": "tabla", **resultado["tabla"]})
        return registro, eventos
    return registro, eventos_de(resultado)


def _politica(pregunta, registro, contexto, args):
    """Rama de politicas: RAG sobre los 24 fragmentos del corpus."""
    retriever = contexto["retriever"] or R.Retriever(R.load_corpus())
    contexto["retriever"] = retriever  # se arma una vez por proceso
    hits = retriever.search(pregunta, k=3)
    fragmentos = [c for _, c in hits]
    registro["fragmentos"] = [c["title"] for c in fragmentos]

    if contexto["model"] is None:
        return registro, [{"tipo": "texto", "texto": "fragmentos: "
                           + ", ".join(c["title"] for c in fragmentos)}]

    respuesta = R.generate(contexto["model"], contexto["tok"],
                           R.build_prompt(contexto["tok"], pregunta, fragmentos), imprimir=False)
    registro["respuesta"] = respuesta["text"]
    return registro, [{"tipo": "texto", "texto": respuesta["text"]},
                      {"tipo": "fuente", "texto": ", ".join(c["title"] for c in fragmentos)}]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Asistente con herramientas: Kev enruta, SQL responde.")
    ap.add_argument("pregunta", nargs="*")
    ap.add_argument("--lote", metavar="ARCHIVO", help="una pregunta por linea")
    ap.add_argument("--herramienta", choices=list(H.CATALOGO) + ["politica"],
                    help="fija la herramienta y salta a Kev")
    ap.add_argument("--params", metavar="JSON", help="fija los parametros y salta al modelo")
    ap.add_argument("--no-llm", action="store_true", help="no carga el modelo de 6 GB")
    ap.add_argument("--json", metavar="ARCHIVO", help="guarda los registros")
    ap.add_argument("--debug", action="store_true", help="muestra la respuesta cruda del modelo")
    ap.add_argument("--llm", default=R.LLM)
    args = ap.parse_args()

    preguntas = ([linea.strip() for linea in Path(args.lote).read_text(encoding="utf-8").splitlines()
                  if linea.strip() and not linea.strip().startswith("#")]
                 if args.lote else [" ".join(args.pregunta)])
    if not preguntas[0]:
        ap.error("falta la pregunta o --lote ARCHIVO")

    if not H.DB.exists():
        import datos
        datos.crear()
        print("base de datos creada")

    t = time.time()
    server, _ = R.load_kev(R.KEV)
    print(f"Kev cargado en {time.time() - t:.1f} s")

    contexto = {"server": server, "retriever": None, "model": None, "tok": None}
    if not args.no_llm:
        t = time.time()
        contexto["model"], contexto["tok"], carga = R.load_llm(args.llm)
        print(f"{args.llm.split('/')[-1]} cargado en {carga:.1f} s")

    registros = []
    for i, pregunta in enumerate(preguntas, 1):
        print(f"\n=== [{i}/{len(preguntas)}] {pregunta}" if len(preguntas) > 1 else f"\n{pregunta}")
        registro, eventos = asistir(pregunta, contexto, args)
        imprimir(eventos)
        registros.append(registro)

    if args.json:
        Path(args.json).write_text(json.dumps(registros, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        print(f"\nregistros en {args.json}")


if __name__ == "__main__":
    main()
