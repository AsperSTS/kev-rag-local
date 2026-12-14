"""Encoder visual con contrato unico: imagen a vector y texto a vector.

    from visual import encoder
    e = encoder.cargar()
    v = e.imagenes(["celdas/P001.png"])
    t = e.textos(["cable calibre 12"])

La idea es cambiar de modelo sin tocar indice ni busqueda. Hoy hay un solo
backend: SigLIP2 base, que es la linea base barata. Cuando se pruebe
Qwen3-VL-Embedding, se agrega aqui y se reconstruye el indice con otra llave.

Ojo con transformers 5: `get_image_features` ya no sirve para un lote suelto de
imagenes, pide tambien input_ids. Por eso se llaman los submodulos directo
(`vision_model`, `text_model`) y se toma `pooler_output`. SigLIP no lleva
proyeccion aparte: las dos torres ya salen en 768 y se comparan por coseno.

Los pesos viven en tools/models/hf/hub por rag/entorno.py. Nada se descarga a
~/.cache: si falta, entra al repo.
"""

import os
from pathlib import Path

import numpy as np

import entorno  # noqa: F401  fija HF_HOME antes de transformers

NOMBRE_POR_DEFECTO = "google/siglip2-base-patch16-224"
CORTOS = {
    "google/siglip2-base-patch16-224": "siglip2-base",
    "google/siglip2-base-patch16-256": "siglip2-base-256",
    "google/siglip2-large-patch16-256": "siglip2-large",
}

_cache = {}


class Encoder:
    """Contrato: vectores unitarios float32, una fila por entrada."""

    def __init__(self, nombre, modelo, procesador, device):
        self.nombre = nombre
        self.corto = CORTOS.get(nombre, nombre.split("/")[-1])
        self.modelo = modelo
        self.procesador = procesador
        self.device = device

    @property
    def dim(self):
        return int(self.modelo.config.vision_config.hidden_size)

    def _normalizar(self, arreglo):
        arreglo = np.asarray(arreglo, dtype="float32")
        norma = np.maximum(np.linalg.norm(arreglo, axis=1, keepdims=True), 1e-9)
        return arreglo / norma

    def imagenes(self, rutas, lote=16):
        import torch
        from PIL import Image

        def abrir(fuente):
            if isinstance(fuente, np.ndarray):
                return Image.fromarray(fuente).convert("RGB")
            if isinstance(fuente, Image.Image):
                return fuente.convert("RGB")
            return Image.open(fuente).convert("RGB")

        salida = []
        with torch.no_grad():
            for inicio in range(0, len(rutas), lote):
                fotos = [abrir(r) for r in rutas[inicio:inicio + lote]]
                entradas = self.procesador(images=fotos, return_tensors="pt").to(self.device)
                salida.append(self.modelo.vision_model(**entradas).pooler_output.float().cpu().numpy())
        return self._normalizar(np.vstack(salida))

    def textos(self, textos, lote=16):
        import torch

        salida = []
        with torch.no_grad():
            for inicio in range(0, len(textos), lote):
                pedazo = list(textos[inicio:inicio + lote])
                entradas = self.procesador(text=pedazo, padding="max_length", truncation=True,
                                           max_length=64, return_tensors="pt").to(self.device)
                salida.append(self.modelo.text_model(**entradas).pooler_output.float().cpu().numpy())
        return self._normalizar(np.vstack(salida))


def _device():
    import torch

    pedido = os.environ.get("VISUAL_DEVICE")
    if pedido:
        return pedido
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def cargar(nombre=None):
    """Carga (o reutiliza) el encoder. La primera vez descarga si falta."""
    nombre = nombre or os.environ.get("VISUAL_ENCODER") or NOMBRE_POR_DEFECTO
    if nombre in _cache:
        return _cache[nombre]

    from transformers import AutoModel, AutoProcessor

    device = _device()
    procesador = AutoProcessor.from_pretrained(nombre)
    modelo = AutoModel.from_pretrained(nombre).to(device).eval()
    _cache[nombre] = Encoder(nombre, modelo, procesador, device)
    return _cache[nombre]
