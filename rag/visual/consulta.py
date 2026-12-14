"""Una foto entra, una lista corta de candidatos sale.

    from visual import consulta
    r = consulta.identificar("foto.jpg", k=5)
    r["duda"], r["candidatos"], r["ms"]

Contrato, igual al de las herramientas: la cifra y el nombre salen del catalogo,
no del modelo. La foto solo propone; el usuario confirma. Si el mejor no saca
ventaja clara sobre el segundo, se devuelve duda con la lista, nunca una
respuesta segura equivocada.
"""

import time

import numpy as np

import catalogo
from visual import encoder, indice, recorte

# Umbrales de la linea base. Se ajustan con el benchmark de fotos reales.
SCORE_MINIMO = 0.72
VENTAJA_MINIMA = 0.02

_cache = {"indice": None}


def _indice():
    if _cache["indice"] is None:
        _cache["indice"] = indice.cargar()
    return _cache["indice"]


def vectorizar(ruta_foto, guardar=None):
    """Foto -> (vector, ms de recorte y encoder)."""
    enc = encoder.cargar()  # fuera del reloj: la carga es una sola vez por proceso

    t = time.time()
    limpia = recorte.recortar(ruta_foto, destino=guardar)
    ms_recorte = round((time.time() - t) * 1000)

    t = time.time()
    vector = enc.imagenes([np.asarray(limpia)])
    ms_encoder = round((time.time() - t) * 1000)
    return vector[0], {"recorte": ms_recorte, "encoder": ms_encoder}, limpia


def identificar(ruta_foto, k=5, guardar=None):
    """Contrato de candidatos. Nunca lanza por calidad: si no hay, devuelve duda."""
    t = time.time()
    vector, ms, limpia = vectorizar(ruta_foto, guardar=guardar)
    candidatos = _indice().buscar(vector, k=k)

    mejor = candidatos[0]["score"] if candidatos else 0.0
    segundo = candidatos[1]["score"] if len(candidatos) > 1 else 0.0
    duda = mejor < SCORE_MINIMO or (mejor - segundo) < VENTAJA_MINIMA

    return {
        "tipo": "candidatos",
        "duda": bool(duda),
        "mejor": candidatos[0]["codigo"] if candidatos else None,
        "candidatos": [
            {**c, "alt": f"{c['nombre']}, {c['marca']}"} for c in candidatos
        ],
        "entrada": str(limpia) if guardar else None,
        "ms": {**ms, "busqueda": round((time.time() - t) * 1000 - ms["recorte"] - ms["encoder"]),
               "total": round((time.time() - t) * 1000)},
        "encoder": encoder.cargar().corto,
    }


def confirmar(codigo):
    """El usuario eligio. Devuelve la fila del catalogo para seguir el flujo."""
    filas = _indice().por_codigo
    fila = filas.get(codigo)
    if not fila:
        return None
    return {"codigo": fila["codigo"], "nombre": fila["nombre"], "marca": fila.get("marca", ""),
            "categoria": fila.get("categoria", ""), "archivo": str(catalogo.ruta(fila))}
