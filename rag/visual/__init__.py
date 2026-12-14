"""Busqueda visual del catalogo de la tlapaleria.

Piezas:

    encoder   SigLIP2 (u otro) detras de un contrato unico
    recorte   separa el producto de la foto con rembg, u2net o umbral de borde
    indice    vectores de las 204 celdas y busqueda por coseno
    consulta  foto -> candidatos, con regla de duda
"""

from visual import consulta, encoder, indice, recorte  # noqa: F401
