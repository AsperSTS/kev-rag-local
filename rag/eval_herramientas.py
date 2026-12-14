"""Mide las tres decisiones del asistente, por separado.

    python rag/eval_herramientas.py             # enrutado + parametros (carga el 9B)
    python rag/eval_herramientas.py --solo-router   # sin el modelo grande, 5 segundos

Tres numeros, de mas grave a menos:
    enrutado    Kev eligio la herramienta correcta
    parametros  con la herramienta correcta, el JSON trae los datos correctos
    resultado   la herramienta corrio sin error y devolvio algo

Los parametros se comparan por su efecto: el nombre del producto que escribio el
modelo se resuelve contra el catalogo, asi "cable 12" y "cable calibre 12" cuentan
igual, pero "cable 10" no.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kev"))
sys.path.insert(0, str(HERE))

import rag as R  # noqa: E402
import herramientas as H  # noqa: E402
import asistente as A  # noqa: E402

CASOS = HERE / "casos_herramientas.jsonl"


def cargar_casos():
    return [json.loads(linea) for linea in CASOS.read_text(encoding="utf-8").splitlines() if linea.strip()]


def comparar_params(herramienta, esperados, obtenidos):
    """Devuelve (ok, detalle). Compara por efecto, no por texto."""
    if obtenidos is None:
        return False, "sin parametros"

    # "entre 2025 y 2026" no tiene orden: el par de anios es lo que importa.
    if esperados.get("anio_a") and esperados.get("anio_b"):
        par = {esperados["anio_a"], esperados["anio_b"]}
        if {obtenidos.get("anio_a"), obtenidos.get("anio_b")} == par:
            esperados = {k: v for k, v in esperados.items() if k not in ("anio_a", "anio_b")}

    for campo, esperado in esperados.items():
        if esperado is None:
            continue
        obtenido = obtenidos.get(campo)
        if obtenido is None:
            return False, f"falta {campo}"
        if campo in ("producto", "almacen"):
            if H.canonico(obtenido) != H.canonico(esperado):
                return False, f"{campo}: {obtenido!r} no es {esperado!r}"
        elif campo == "metrica":
            if H._norm(obtenido) != H._norm(esperado):
                return False, f"{campo}: {obtenido!r} no es {esperado!r}"
        elif str(obtenido) != str(esperado):
            return False, f"{campo}: {obtenido!r} no es {esperado!r}"
    return True, "ok"


def main():
    ap = argparse.ArgumentParser(description="Mide enrutado y parametros de las herramientas.")
    ap.add_argument("--solo-router", action="store_true", help="no carga el modelo de 6 GB")
    ap.add_argument("--llm", default=R.LLM)
    args = ap.parse_args()

    casos = cargar_casos()
    print(f"{len(casos)} casos\n")

    server, _ = R.load_kev(R.KEV)
    model = tok = None
    if not args.solo_router:
        model, tok, carga = R.load_llm(args.llm)
        print(f"{args.llm.split('/')[-1]} cargado en {carga:.1f} s")

    aciertos_router = 0
    aciertos_params = 0
    aciertos_todo = 0
    problemas = []
    t0 = time.time()

    for i, caso in enumerate(casos, 1):
        pregunta = caso["pregunta"]
        esperada = caso["herramienta"]

        elegida, probs, _ = A.elegir_herramienta(server, pregunta)
        router_ok = elegida == esperada
        aciertos_router += router_ok

        params_ok = None
        detalle = ""
        if not args.solo_router and caso["params"]:
            # Se le da la herramienta correcta: aqui se mide solo la extraccion.
            obtenidos, error, _ = A.extraer_params(model, tok, esperada, pregunta)
            if error:
                params_ok, detalle = False, error
            else:
                params_ok, detalle = comparar_params(esperada, caso["params"], obtenidos)
                if params_ok:
                    resultado = H.ejecutar(esperada, obtenidos)
                    if resultado["error"]:
                        params_ok, detalle = False, f"herramienta: {H.texto_plano(resultado['resumen'])[:60]}"
            aciertos_params += bool(params_ok)

        if router_ok and params_ok is not False:
            aciertos_todo += 1
        if not router_ok or params_ok is False:
            problemas.append((pregunta, esperada, elegida, detalle))
        print(f"  [{i:2}/{len(casos)}] {'ok ' if router_ok else 'X  '} {elegida:12} {pregunta[:46]}"
              + ("" if params_ok is None else ("  params ok" if params_ok else f"  {detalle}")))

    total = len(casos)
    print(f"\nenrutado    {aciertos_router}/{total}  {aciertos_router / total:.0%}")
    if not args.solo_router:
        con_params = sum(1 for c in casos if c["params"])
        print(f"parametros  {aciertos_params}/{con_params}  {aciertos_params / con_params:.0%}")
        print(f"completas   {aciertos_todo}/{total}  {aciertos_todo / total:.0%}")
    print(f"tiempo      {time.time() - t0:.0f} s")

    if problemas:
        print("\nproblemas:")
        for pregunta, esperada, elegida, detalle in problemas:
            print(f"  {pregunta[:50]:50} esperaba {esperada:12} quedo {elegida:12} {detalle}")


if __name__ == "__main__":
    main()
