"""Un solo contrato para hablar con el modelo, el VLM y el OCR.

    import backends
    backends.chat([{"role": "user", "content": "hola"}])
    backends.caption("foto.jpg")
    backends.ocr("pagina.png")
    backends.embed(["texto"], kind="query")

El motor sale de rag/config.json. La misma llamada funciona con:

    mlx          en proceso, solo Mac (mlx-lm)
    openai       Ollama, vLLM, llama.cpp, LM Studio, cualquier /v1

Nada de esto importa mlx ni torch al cargar el modulo. Cada motor se importa la
primera vez que se usa, para que el arranque en frio no arrastre 7 GB sin motivo.
"""

import base64
import json
import mimetypes
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import config

_lock = threading.Lock()
_cache = {"texto": None, "vision": None, "emb": None}


def plan():
    return config.cargar()


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

def _limpiar(texto):
    """Quita bloques de razonamiento y espacios sobrantes."""
    texto = re.sub(r" thinking.*?(?:</think>|$)", "", texto, flags=re.S)
    return texto.strip()


def _mensajes(messages):
    return [{"role": m["role"], "content": m["content"]} for m in messages]


def _plantilla(tok, messages):
    try:
        return tok.apply_chat_template(_mensajes(messages), add_generation_prompt=True,
                                       tokenize=False, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(_mensajes(messages), add_generation_prompt=True,
                                       tokenize=False)


def _mlx_texto(messages, max_tokens):
    from mlx_lm import load, stream_generate

    if _cache["texto"] is None:
        t = time.time()
        modelo, tok = load(plan()["chat"]["modelo"])
        _cache["texto"] = (modelo, tok, time.time() - t)

    modelo, tok, _ = _cache["texto"]
    prompt = _plantilla(tok, messages)
    partes = [r.text for r in stream_generate(modelo, tok, prompt=prompt, max_tokens=max_tokens)]
    return _limpiar("".join(partes))


def _url_chat(base):
    base = (base or "").rstrip("/")
    return base + "/chat/completions" if base.endswith("/v1") else base + "/v1/chat/completions"


def _openai(messages, max_tokens, base, modelo, imagen=None, timeout=300):
    """POST a cualquier endpoint compatible con OpenAI. Imagen en base64 si hay."""
    cuerpo = _mensajes(messages)
    if imagen:
        datos = _data_uri(Path(imagen))
        ultimo = cuerpo[-1]
        texto = ultimo["content"] if isinstance(ultimo["content"], str) else json.dumps(ultimo["content"])
        cuerpo[-1] = {"role": "user", "content": [
            {"type": "text", "text": texto},
            {"type": "image_url", "image_url": {"url": datos}},
        ]}
    payload = {"model": modelo, "messages": cuerpo, "max_tokens": max_tokens,
               "temperature": 0.0, "stream": False}
    req = urllib.request.Request(
        _url_chat(base), data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"{base} respondio {e.code}: {detalle}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"no pude hablar con {base}. Enciende el motor o revisa LLM_BASE_URL: {e.reason}") from e
    try:
        return _limpiar(datos["choices"][0]["message"]["content"])
    except (KeyError, IndexError) as e:
        raise RuntimeError(f"respuesta rara de {base}: {str(datos)[:300]}") from e


def _data_uri(ruta):
    tipo = mimetypes.guess_type(ruta.name)[0] or "image/jpeg"
    return f"data:{tipo};base64," + base64.b64encode(ruta.read_bytes()).decode("ascii")


def _mlx_vision(texto, imagen, max_tokens):
    """Qwen3-VL por mlx-vlm. Libera el 9B si estaba cargado: no caben juntos."""
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config

    if _cache["texto"] is not None:
        _cache["texto"] = None
        import gc
        gc.collect()
        try:
            import mlx.core as mx
            mx.clear_cache()
        except Exception:
            pass

    if _cache["vision"] is None:
        modelo = plan()["vision"]["modelo"]
        t = time.time()
        m, proc = load(modelo)
        _cache["vision"] = (m, proc, load_config(modelo), time.time() - t)

    modelo, proc, cfg, _ = _cache["vision"]
    prompt = apply_chat_template(proc, cfg, texto, num_images=1)
    salida = generate(modelo, proc, prompt, image=[str(imagen)],
                      max_tokens=max_tokens, temperature=0.0, verbose=False)
    texto = getattr(salida, "text", salida)
    return _limpiar(str(texto))


def chat(messages, max_tokens=320):
    """Texto. Un hilo a la vez: MLX no es seguro entre hilos y 16 GB no dan para dos."""
    p = plan()["chat"]
    with _lock:
        if p["motor"] == "mlx":
            return _mlx_texto(messages, max_tokens)
        return _openai(messages, max_tokens, p["base_url"], p["modelo"])


_CAPTION = (
    "Describe esta imagen para un buscador interno en espanol. Di que muestra, los "
    "rotulos, los pasos si es un diagrama y cualquier cifra visible. Transcribe el "
    "texto literal entre comillas. No interpretes ni calcules. Responde solo JSON con "
    'las llaves "descripcion" y "texto_visible".'
)


def caption(imagen, instruccion=_CAPTION, max_tokens=320):
    """Una imagen a texto. Usa el motor de vision del plan."""
    v = plan()["vision"]
    if not v["motor"]:
        raise RuntimeError("sin motor de vision: instala mlx-vlm en Mac o levanta Ollama")
    with _lock:
        if v["motor"] == "mlx-vlm":
            return _mlx_vision(instruccion, Path(imagen), max_tokens)
        return _openai([{"role": "user", "content": instruccion}], max_tokens,
                       v["base_url"], v["modelo"], imagen=imagen)


def caption_json(imagen, instruccion=_CAPTION):
    """caption() pero devuelve dict. Si el modelo no dio JSON, lo envuelve."""
    texto = caption(imagen, instruccion)
    bloque = re.search(r"\{.*\}", texto, flags=re.S)
    if bloque:
        try:
            datos = json.loads(bloque.group())
            if isinstance(datos, dict):
                return datos
        except json.JSONDecodeError:
            pass
    return {"descripcion": texto, "texto_visible": ""}


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------

def _ocr_vision(ruta, idioma):
    from ocrmac import ocrmac

    resultado = ocrmac.OCR(str(ruta), language_preference=[idioma, "es", "en"]).recognize()
    return " ".join(t[0] for t in resultado if t and t[0]).strip()


def _ocr_tesseract(ruta, idioma):
    salida = subprocess.run(["tesseract", str(ruta), "stdout", "-l", idioma, "--psm", "6"],
                            capture_output=True, text=True, timeout=120)
    if salida.returncode != 0:
        raise RuntimeError(salida.stderr.strip()[:300] or "tesseract fallo")
    return salida.stdout.strip()


def _ocr_rapidocr(ruta):
    from rapidocr import RapidOCR

    motor = RapidOCR()
    salida = motor(str(ruta))
    if hasattr(salida, "txts"):
        return " ".join(t for t in salida.txts if t).strip()
    if isinstance(salida, tuple):
        cajas = salida[0] or []
        return " ".join(c[1] for c in cajas if len(c) > 1).strip()
    return str(salida).strip()


def ocr(ruta, idioma=None):
    """Texto visible de una imagen o pagina. Cadena vacia si no hay OCR."""
    p = plan()["ocr"]
    backend, idioma = p["backend"], idioma or p.get("idioma", "spa")
    if not backend:
        return ""
    if backend == "vision":
        return _ocr_vision(ruta, idioma)
    if backend == "tesseract":
        return _ocr_tesseract(ruta, idioma)
    if backend == "rapidocr":
        return _ocr_rapidocr(ruta)
    if backend == "vlm":
        return caption(ruta, "Transcribe todo el texto visible, literal, sin comentarios.")
    raise RuntimeError(f"OCR_BACKEND desconocido: {backend}")


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------

def embed(texts, kind="passage"):
    """Vectores unitarios de e5 en el device del plan. Lista de textos -> matriz."""
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    e = plan()["embeddings"]
    device = e["device"]
    if _cache["emb"] is None or _cache["emb"][0] != (e["modelo"], device):
        tok = AutoTokenizer.from_pretrained(e["modelo"])
        mod = AutoModel.from_pretrained(e["modelo"]).to(device).eval()
        _cache["emb"] = ((e["modelo"], device), tok, mod, torch)

    _, tok, mod, torch_mod = _cache["emb"]
    prefijo = f"{kind}: "
    salida = []
    with torch_mod.no_grad():
        for i in range(0, len(texts), 16):
            lote = [prefijo + t for t in texts[i:i + 16]]
            enc = tok(lote, padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
            oculto = mod(**enc).last_hidden_state
            mascara = enc["attention_mask"].unsqueeze(-1).float()
            salida.append(((oculto * mascara).sum(1) / mascara.sum(1).clamp(min=1e-6)).cpu().numpy())
    vectores = np.vstack(salida).astype("float32")
    return vectores / np.maximum(np.linalg.norm(vectores, axis=1, keepdims=True), 1e-9)


# ---------------------------------------------------------------------------
# Calentado y diagnostico
# ---------------------------------------------------------------------------

def caliente():
    """Deja el motor listo. En openai comprueba que responde y que el modelo existe."""
    p = plan()["chat"]
    if p["motor"] == "mlx":
        return chat([{"role": "user", "content": "Responde solo: ok"}], max_tokens=8)
    base = (p["base_url"] or "").rstrip("/")
    try:
        with urllib.request.urlopen(base + "/models", timeout=3) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError(f"no responde {base}: {e}") from e

    if "11434" in base:  # Ollama: avisar si falta el modelo antes de fallar raro
        disponibles = [m.get("id", "") for m in datos.get("data", [])]
        if not any(m == p["modelo"] or m.startswith(p["modelo"] + ":") for m in disponibles):
            raise RuntimeError(
                f"falta el modelo {p['modelo']} en Ollama. Corre: ollama pull {p['modelo']}")
    return True


def estado():
    p = plan()
    return {
        "hardware": p["hardware"], "chat": p["chat"], "vision": p["vision"],
        "embeddings": p["embeddings"], "ocr": p["ocr"], "notas": p.get("notas", []),
        "cargado": {"texto": _cache["texto"] is not None,
                    "vision": _cache["vision"] is not None,
                    "emb": _cache["emb"] is not None},
    }


def diagnostico():
    p = plan()
    print(config.resumen(p), "\n")
    if p["chat"]["motor"] == "openai":
        print("chat     ", "responde" if caliente() else "no responde")

    textos = ["incapacidad por accidente de trabajo", "vacaciones y dias por antiguedad"]
    t = time.time()
    v = embed(textos)
    print(f"embeddings {v.shape} en {time.time() - t:.2f} s, coseno {float(v[0] @ v[1]):.3f}")

    if p["ocr"]["backend"]:
        try:
            import tempfile

            from PIL import Image, ImageDraw
            tmp = Path(tempfile.gettempdir()) / "ocr-prueba.png"
            img = Image.new("RGB", (420, 90), "white")
            ImageDraw.Draw(img).text((12, 30), "Prueba OCR 12345 vacaciones", fill="black")
            img.save(tmp)
            print(f"ocr        {ocr(tmp)!r}")
        except Exception as e:
            print(f"ocr        error: {e}")
    else:
        print("ocr        sin backend")

    if p["vision"]["motor"]:
        print(f"vision     {p['vision']['motor']} {p['vision']['modelo']} (no se carga aqui)")


if __name__ == "__main__":
    diagnostico()
