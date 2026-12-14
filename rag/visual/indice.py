"""Indice visual: vectores de las celdas del catalogo y busqueda por coseno.

    from visual import indice
    idx = indice.cargar()          # construye la primera vez
    idx.buscar(vector, k=5)

El npz lleva los vectores y los codigos; el manifiesto sigue siendo la fuente de
verdad de nombres y marcas. Si el manifiesto cambia, la llave del cache cambia y
se reconstruye solo.

    python -m visual.cli construir
"""

import hashlib
import json
import time
from pathlib import Path

import numpy as np

import catalogo
from visual import encoder

RAIZ = Path(__file__).resolve().parent.parent.parent
SALIDA = RAIZ / "rag" / "data" / "indice"
_cache = {"indice": None, "llave": None}


def _llave(nombre_encoder):
    """Hash del manifiesto y del encoder. Cambia cualquiera y se rehace el indice."""
    crudo = catalogo.MANIFIESTO.read_bytes()
    resumen = hashlib.sha256(crudo).hexdigest()[:10]
    return f"visual-{nombre_encoder}-{resumen}"


class Indice:
    def __init__(self, vectores, filas, nombre_encoder, ruta=None):
        self.vectores = vectores
        self.filas = filas
        self.nombre_encoder = nombre_encoder
        self.ruta = ruta
        self.por_codigo = {f["codigo"]: f for f in filas}

    def __len__(self):
        return len(self.filas)

    def buscar(self, vector, k=5):
        """Top k por producto punto. Los vectores ya son unitarios."""
        vector = np.asarray(vector, dtype="float32").reshape(-1)
        vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
        puntos = self.vectores @ vector
        orden = np.argsort(-puntos)[:max(1, k)]
        salida = []
        for i in orden:
            fila = self.filas[int(i)]
            salida.append({
                "codigo": fila["codigo"],
                "nombre": fila["nombre"],
                "marca": fila.get("marca", ""),
                "categoria": fila.get("categoria", ""),
                "score": float(puntos[int(i)]),
                "archivo": str(catalogo.ruta(fila)),
            })
        return salida


def construir(encoder_obj=None, forzar=False):
    """Vectoriza todo el catalogo y guarda el npz. Devuelve el Indice."""
    enc = encoder_obj or encoder.cargar()
    llave = _llave(enc.corto)
    destino = SALIDA / f"{llave}.npz"
    filas = catalogo.cargar()

    if destino.is_file() and not forzar:
        return _leer(destino, enc.corto)

    if not filas:
        raise RuntimeError("el catalogo esta vacio")

    inicio = time.time()
    vectores = []
    for i in range(0, len(filas), 32):
        lote = filas[i:i + 32]
        vectores.append(enc.imagenes([catalogo.ruta(f) for f in lote]))
        print(f"  {min(i + 32, len(filas))}/{len(filas)}", flush=True)
    matriz = np.vstack(vectores).astype("float32")

    SALIDA.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(destino, vectores=matriz,
                        codigos=np.array([f["codigo"] for f in filas]))
    meta = {"encoder": enc.nombre, "corto": enc.corto, "dim": int(matriz.shape[1]),
            "n": int(matriz.shape[0]), "segundos": round(time.time() - inicio, 1),
            "fecha": time.strftime("%Y-%m-%d %H:%M")}
    destino.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"  indice {destino.name}: {meta['n']} x {meta['dim']} en {meta['segundos']} s")
    return _leer(destino, enc.corto)


def _leer(destino, corto):
    datos = np.load(destino)
    codigos = list(datos["codigos"])
    mapa = catalogo.por_codigo()
    filas = [mapa[c] for c in codigos]
    return Indice(datos["vectores"], filas, corto, ruta=destino)


def cargar(nombre_encoder=None, forzar=False):
    """Indice en memoria. Se reutiliza hasta que cambie el manifiesto o el encoder."""
    enc = encoder.cargar(nombre_encoder)
    llave = _llave(enc.corto)
    if _cache["indice"] is not None and _cache["llave"] == llave and not forzar:
        return _cache["indice"]
    idx = construir(enc, forzar=forzar)
    _cache.update(indice=idx, llave=llave)
    return idx
