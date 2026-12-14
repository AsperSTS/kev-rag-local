"""Separar el producto de la foto antes de vectorizarla.

    from visual import recorte
    recorte.recortar("foto.jpg")        # -> PIL.Image 1024x1024, fondo blanco

Cadena, de mejor a mas barato:

1. rembg, si esta instalado. Es el que mejor corta pelo, manos y reflejos.
2. u2net.onnx con onnxruntime, si el archivo existe. Mismo modelo, sin rembg.
3. Umbral de borde: estima el color de fondo en las esquinas y corta lo distinto.

El paso 3 existe para que el pipeline nunca dependa de una descarga de 176 MB.
Si el fondo es una escena compleja, el paso 3 falla suave: devuelve la foto
completa recortada al centro, que es peor pero no rompe.
"""

import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

RAIZ = Path(__file__).resolve().parent.parent.parent
LADO = 1024
MARGEN = 0.08
U2NET = Path(os.environ.get("U2NET", RAIZ / "tools" / "models" / "u2net.onnx"))
_cache_rembg = {"sesion": None}


def _a_rgba(imagen):
    return imagen.convert("RGBA")


# ---------------------------------------------------------------------------
# Segmentadores
# ---------------------------------------------------------------------------

def _rembg(imagen):
    """rembg con u2netp (4.7 MB). Los pesos se quedan en tools/models."""
    os.environ.setdefault("U2NET_HOME", str(RAIZ / "tools" / "models"))
    from rembg import new_session, remove

    if _cache_rembg["sesion"] is None:
        _cache_rembg["sesion"] = new_session(os.environ.get("REMBG_MODELO", "u2netp"))
    return remove(imagen.convert("RGB"), session=_cache_rembg["sesion"])


def _u2net(imagen):
    """u2netp/u2net en onnxruntime. Entrada 320x320 normalizada, salida alfa."""
    import onnxruntime as ort

    sesion = ort.InferenceSession(str(U2NET), providers=["CPUExecutionProvider"])
    entrada = sesion.get_inputs()[0].name
    pequena = imagen.convert("RGB").resize((320, 320), Image.LANCZOS)
    arreglo = np.asarray(pequena).astype("float32") / 255.0
    media = np.array([0.485, 0.456, 0.406], dtype="float32")
    desvio = np.array([0.229, 0.224, 0.225], dtype="float32")
    arreglo = (arreglo - media) / desvio
    arreglo = arreglo.transpose(2, 0, 1)[None]
    salida = sesion.run(None, {entrada: arreglo})[0][0][0]
    salida = (salida - salida.min()) / max(float(salida.max() - salida.min()), 1e-6)
    alfa = Image.fromarray((salida * 255).astype("uint8")).resize(imagen.size, Image.LANCZOS)
    rgba = imagen.convert("RGBA")
    rgba.putalpha(alfa)
    return rgba


def _por_borde(imagen, tolerancia=34):
    """Fondo estimado en las esquinas. Lo que se aleja, es producto."""
    rgb = np.asarray(imagen.convert("RGB")).astype("int16")
    alto, ancho = rgb.shape[:2]
    esquinas = np.concatenate([
        rgb[:alto // 12, :ancho // 12].reshape(-1, 3),
        rgb[:alto // 12, -ancho // 12:].reshape(-1, 3),
        rgb[-alto // 12:, :ancho // 12].reshape(-1, 3),
        rgb[-alto // 12:, -ancho // 12:].reshape(-1, 3),
    ])
    fondo = np.median(esquinas, axis=0)
    distancia = np.linalg.norm(rgb - fondo, axis=2)
    mascara = (distancia > tolerancia).astype("uint8")

    if mascara.mean() > 0.90 or mascara.mean() < 0.01:
        return imagen.convert("RGBA")

    # Limpieza: cierra huecos y quita motas con morfologia barata.
    from scipy import ndimage

    mascara = ndimage.binary_closing(mascara, iterations=2)
    etiquetas, cuantas = ndimage.label(mascara)
    if cuantas == 0:
        return imagen.convert("RGBA")
    tamanos = ndimage.sum(mascara, etiquetas, range(1, cuantas + 1))
    mayor = int(np.argmax(tamanos)) + 1
    mascara = (etiquetas == mayor).astype("uint8") * 255
    alfa = Image.fromarray(mascara).filter(ImageFilter.GaussianBlur(1))
    rgba = imagen.convert("RGBA")
    rgba.putalpha(alfa)
    return rgba


def segmentar(imagen):
    """RGBA con alfa del producto. Nunca lanza: si todo falla, la foto tal cual."""
    try:
        return _rembg(imagen)
    except Exception:
        pass
    if U2NET.is_file():
        try:
            return _u2net(imagen)
        except Exception:
            pass
    try:
        return _por_borde(imagen)
    except Exception:
        return imagen.convert("RGBA")


# ---------------------------------------------------------------------------
# Normalizacion
# ---------------------------------------------------------------------------

def _caja_alfa(rgba):
    alfa = np.asarray(rgba.getchannel("A"))
    ys, xs = np.flatnonzero((alfa > 12).sum(1) >= 3), np.flatnonzero((alfa > 12).sum(0) >= 3)
    if len(xs) == 0 or len(ys) == 0:
        return None
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def _normalizar(rgba, caja):
    x0, y0, x1, y1 = caja
    lado = int(max(x1 - x0, y1 - y0) * (1 + 2 * MARGEN))
    lado = max(lado, 16)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    caja_lienzo = (cx - lado // 2, cy - lado // 2, cx + lado // 2, cy + lado // 2)

    lienzo = Image.new("RGB", (lado, lado), "white")
    lienzo.paste(rgba, (-caja_lienzo[0], -caja_lienzo[1]), rgba)

    arreglo = np.asarray(lienzo).astype("float32")
    borde = np.concatenate([
        arreglo[:4].reshape(-1, 3), arreglo[-4:].reshape(-1, 3),
        arreglo[:, :4].reshape(-1, 3), arreglo[:, -4:].reshape(-1, 3),
    ])
    fondo = np.maximum(np.median(borde, axis=0), 1)
    arreglo = np.clip(arreglo * (255.0 / fondo), 0, 255)
    arreglo[arreglo.min(axis=2) > 250] = 255
    return Image.fromarray(arreglo.astype("uint8")).resize((LADO, LADO), Image.LANCZOS)


def recortar(origen, destino=None):
    """Foto suelta -> producto centrado, fondo blanco, 1024 px."""
    if isinstance(origen, (str, Path)):
        imagen = Image.open(origen)
    else:
        imagen = origen
    rgba = segmentar(imagen)
    caja = _caja_alfa(rgba)
    if caja is None:
        caja = (0, 0, imagen.width, imagen.height)
    final = _normalizar(rgba, caja)
    if destino:
        Path(destino).parent.mkdir(parents=True, exist_ok=True)
        final.save(destino)
    return final
