"""Mide el retriever: en cuantas preguntas el fragmento correcto queda en 1er o 3er lugar.

    python rag/eval_retrieval.py
    python rag/eval_retrieval.py --emb intfloat/multilingual-e5-base

Cada pregunta de GOLD trae el titulo del fragmento que deberia responder. Se le pasa
al buscador el area correcta, o sea que esto mide el techo: el retriever suponiendo
que Kev enruto bien. Si el titulo no aparece en el top 3, se imprime el que si salio.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rag as R  # noqa: E402

# (pregunta del usuario, titulo del fragmento que la responde)
GOLD = [
    ("Me corte la mano con una sierra en el taller, que hago?", "Accidentes de trabajo"),
    ("Me corte la mano con una sierra, que hago?", "Accidentes de trabajo"),
    ("Cuantos dias de vacaciones me tocan si llevo 4 anios?", "Vacaciones"),
    ("Quien autoriza una compra de 80 mil pesos?", "Politica de compras y montos"),
    ("Me siento mal y no puedo ir a trabajar, que necesito?", "Incapacidad por enfermedad general"),
    ("Puedo trabajar desde otro pais dos meses?", "Trabajo remoto"),
    ("Cuando me pagan el aguinaldo?", "Aguinaldo y prestaciones"),
    ("Me cai de la escalera en la bodega y me duele la espalda", "Accidentes de trabajo"),
    ("Me duele la espalda despues de cargar cajas todo el dia", "Accidentes de trabajo"),
    ("Cada cuando me revisan los oidos por el ruido de la planta?", "Examenes medicos y vigilancia"),
    ("Como pido el reembolso de un viaje de trabajo?", "Reembolso de gastos de viaje"),
    ("Tengo que viajar a Monterrey por trabajo, quien paga el hotel?", "Reembolso de gastos de viaje"),
    ("Cada cuando sesiona el comite de direccion?", "Comite de direccion"),
    ("Vale la pena comprar una empresa competidora?", "Fusiones y adquisiciones"),
    ("Que pasa si gasto mas de lo presupuestado?", "Presupuesto y control de gasto"),
    ("Necesito terapia psicologica, me lo cubren?", "Salud mental y apoyo psicologico"),
    ("Retienen impuestos si le pago a un freelancer?", "Retenciones a personas fisicas"),
    ("Mi empleado falta tres veces sin avisar, que procede?", "Permisos y ausencias"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", default=R.EMB_MODEL)
    ap.add_argument("--k", type=int, default=3)
    args = ap.parse_args()

    chunks = R.load_corpus()
    retriever = R.Retriever(chunks, args.emb)
    area_of = {c["title"]: c["area"] for c in chunks}
    print(f"{len(GOLD)} preguntas, {len(chunks)} fragmentos, {args.emb}\n")

    top1 = topk = 0
    fails = []
    for question, want in GOLD:
        hits = retriever.search(question, k=args.k, area=area_of.get(want))
        titles = [c["title"] for _, c in hits]
        top1 += bool(titles) and titles[0] == want
        if want in titles:
            topk += 1
        else:
            fails.append((question, titles[0] if titles else "(nada)"))

    print(f"@1 {top1 / len(GOLD):.0%}   @{args.k} {topk / len(GOLD):.0%}")
    if fails:
        print("\nfallos:")
        for question, got in fails:
            print(f"  {question[:52]:52} -> {got}")


if __name__ == "__main__":
    main()
