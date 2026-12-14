"""Banco de pruebas de la busqueda visual con fotos reales.

    python -m visual.evaluar                 usa CATALOGO_DIR/consultas
    python -m visual.evaluar carpeta/ -k 5

Cada foto se llama `<codigo>-<toma>.jpg`, por ejemplo `P002-a.jpg`. La verdad
sale del nombre; el codigo no entra al encoder, solo a la comparacion.

Metricas, separadas como en el resto del proyecto:

    recall@1    el SKU correcto en el primer lugar
    recall@k    el SKU correcto dentro de los k primeros
    segura      respondio uno solo y estaba mal
    aclaracion  devolvio duda con lista. No es falla, es diseño.

Si no hay fotos, avisa y sale sin romper.
"""

import argparse
import sys
import time
from pathlib import Path

import catalogo
from visual import consulta

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def casos(carpeta):
    """[(ruta, codigo)] a partir del nombre. Ignora lo que no empata con el catalogo."""
    codigos = {f["codigo"] for f in catalogo.cargar()}
    encontrados, ignorados = [], []
    for ruta in sorted(carpeta.iterdir()):
        if ruta.suffix.lower() not in EXTENSIONES:
            continue
        codigo = ruta.stem.split("-")[0].strip()
        if codigo in codigos:
            encontrados.append((ruta, codigo))
        else:
            ignorados.append(ruta.name)
    return encontrados, ignorados


def evaluar(carpeta, k=5):
    fotos, ignorados = casos(carpeta)
    if not fotos:
        print(f"sin fotos en {carpeta}. Nombra los archivos <codigo>-a.jpg")
        return 1

    aciertos_1 = aciertos_k = seguras = aclaraciones = 0
    tiempos = []
    fallos = []

    for ruta, esperado in fotos:
        t = time.time()
        r = consulta.identificar(ruta, k=k)
        tiempos.append(time.time() - t)
        codigos = [c["codigo"] for c in r["candidatos"]]
        primero = codigos[0] if codigos else None
        en_lista = esperado in codigos[:k]
        aciertos_1 += primero == esperado
        aciertos_k += en_lista
        if r["duda"]:
            aclaraciones += 1
        elif primero and primero != esperado:
            seguras += 1
        if primero != esperado:
            fallos.append((ruta.name, esperado, primero,
                           "en top %d" % k if en_lista else "fuera",
                           round(r["candidatos"][0]["score"], 3) if codigos else 0))

    total = len(fotos)
    print(f"\n{total} fotos, k={k}, encoder {consulta.encoder.cargar().corto}\n")
    print(f"recall@1     {aciertos_1}/{total}  {aciertos_1 / total:.0%}")
    print(f"recall@{k}     {aciertos_k}/{total}  {aciertos_k / total:.0%}")
    print(f"seguras mal  {seguras}/{total}  {seguras / total:.0%}")
    print(f"aclaracion   {aclaraciones}/{total}  {aclaraciones / total:.0%}")
    print(f"latencia     {sum(tiempos) / total * 1000:.0f} ms por foto")

    if fallos:
        print("\nfallos:")
        for nombre, esperado, primero, donde, score in fallos:
            print(f"  {nombre:14} esperaba {esperado}  quedo {str(primero):6} {donde:9} {score}")
    if ignorados:
        print(f"\nignorados: {', '.join(ignorados)}")
    return 0 if aciertos_k == total else 1


def main():
    ap = argparse.ArgumentParser(description="Mide recall de la busqueda visual.")
    ap.add_argument("carpeta", nargs="?", default=str(catalogo.DIR / "consultas"))
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    return evaluar(Path(args.carpeta), args.k)


if __name__ == "__main__":
    sys.exit(main())
