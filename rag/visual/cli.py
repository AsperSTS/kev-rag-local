"""Linea de comandos del indice visual.

    python -m visual.cli validar                 revisa el manifiesto
    python -m visual.cli construir [--forzar]    vectoriza las 204 celdas
    python -m visual.cli buscar foto.jpg -k 5    una foto, cinco candidatos
    python -m visual.cli prueba                  ida y vuelta con 20 celdas
"""

import argparse
import json
import sys
import time

import catalogo
from visual import consulta, encoder, indice


def _validar():
    problemas = catalogo.validar()
    print(f"{len(catalogo.cargar())} productos en {catalogo.DIR}")
    if not problemas:
        print("manifiesto valido")
        return 0
    for p in problemas[:30]:
        print(f"  {p}")
    print(f"{len(problemas)} problemas")
    return 1


def _construir(forzar):
    enc = encoder.cargar()
    print(f"encoder {enc.nombre} en {enc.device}, dim {enc.dim}")
    idx = indice.construir(enc, forzar=forzar)
    print(f"listo: {len(idx)} vectores de {idx.vectores.shape[1]}")
    return 0


def _buscar(ruta, k):
    r = consulta.identificar(ruta, k=k)
    for c in r["candidatos"]:
        print(f"  {c['score']:.3f}  {c['codigo']}  {c['nombre']}  ({c['marca']})")
    print(f"\n  duda: {r['duda']}  mejor: {r['mejor']}  ms: {r['ms']}")
    return 0


def _prueba():
    """Cada celda contra el indice: debe recuperarse a si misma en el primer lugar."""
    idx = indice.cargar()
    filas = catalogo.cargar()
    aciertos, tiempos = 0, []
    fallos = []
    for fila in filas:
        t = time.time()
        vector = encoder.cargar().imagenes([catalogo.ruta(fila)])[0]
        tiempos.append(time.time() - t)
        primero = idx.buscar(vector, k=1)[0]
        if primero["codigo"] == fila["codigo"]:
            aciertos += 1
        else:
            fallos.append((fila["codigo"], primero["codigo"], round(primero["score"], 3)))
    total = len(filas)
    print(f"imagen@1 {aciertos}/{total} {aciertos / total:.1%}")
    print(f"encoder  {sum(tiempos) / len(tiempos) * 1000:.0f} ms por imagen")
    if fallos:
        print("fallos:")
        for f in fallos[:12]:
            print(f"  {f[0]} -> {f[1]} ({f[2]})")
    return 0 if not fallos else 1


def main():
    ap = argparse.ArgumentParser(description="Indice visual del catalogo.")
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("validar")
    p = sub.add_parser("construir")
    p.add_argument("--forzar", action="store_true")
    p = sub.add_parser("buscar")
    p.add_argument("foto")
    p.add_argument("-k", type=int, default=5)
    sub.add_parser("prueba")
    args = ap.parse_args()

    if args.orden == "validar":
        return _validar()
    if args.orden == "construir":
        return _construir(args.forzar)
    if args.orden == "buscar":
        return _buscar(args.foto, args.k)
    return _prueba()


if __name__ == "__main__":
    sys.exit(main())
