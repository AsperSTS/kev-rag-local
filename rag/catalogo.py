"""Catalogo de la tlapaleria: manifiesto, validacion y busqueda por codigo.

    import catalogo
    filas = catalogo.cargar()
    catalogo.validar()      # lista de problemas, vacia si esta bien

El directorio sale de CATALOGO_DIR. Por defecto apunta a la prueba de la raiz del
repo (tlapaleria-ferreteria-test). El manifiesto es `productos.jsonl` y cada linea
trae codigo, nombre, marca, categoria, lote, fila, columna y archivo.

Regla de la casa: el codigo es el identificador estable. El nombre visible puede
cambiar; el codigo no. El nombre del archivo se deriva del manifiesto, no al reves.
"""

import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR = Path(os.environ.get("CATALOGO_DIR", RAIZ / "tlapaleria-ferreteria-test")).expanduser().resolve()
MANIFIESTO = DIR / "productos.jsonl"
LADO = 1024


def cargar():
    """Filas del manifiesto, en el orden del archivo."""
    if not MANIFIESTO.exists():
        raise FileNotFoundError(f"falta el manifiesto: {MANIFIESTO}")
    filas = []
    for numero, linea in enumerate(MANIFIESTO.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        fila = json.loads(linea)
        fila.setdefault("archivo", f"celdas/{fila['codigo']}.png")
        filas.append(fila)
    return filas


def por_codigo():
    return {f["codigo"]: f for f in cargar()}


def ruta(fila):
    """Ruta absoluta de la imagen de una fila."""
    return (DIR / fila["archivo"]).resolve()


def validar():
    """Problemas del manifiesto: codigos repetidos, archivos faltantes, tamanos."""
    problemas = []
    vistos = set()
    for fila in cargar():
        codigo = fila.get("codigo")
        if not codigo:
            problemas.append("fila sin codigo")
            continue
        if codigo in vistos:
            problemas.append(f"{codigo}: codigo repetido")
        vistos.add(codigo)
        for campo in ("nombre", "marca", "categoria"):
            if not fila.get(campo):
                problemas.append(f"{codigo}: falta {campo}")
        archivo = ruta(fila)
        if not archivo.is_file():
            problemas.append(f"{codigo}: no existe {fila['archivo']}")
            continue
        try:
            from PIL import Image
            with Image.open(archivo) as im:
                if im.size != (LADO, LADO):
                    problemas.append(f"{codigo}: mide {im.size}, no {LADO}x{LADO}")
                if im.mode not in ("RGB", "RGBA"):
                    problemas.append(f"{codigo}: modo {im.mode}")
        except Exception as e:
            problemas.append(f"{codigo}: no abre ({e})")
    return problemas


if __name__ == "__main__":
    filas = cargar()
    problemas = validar()
    print(f"{len(filas)} productos en {DIR}")
    if problemas:
        print(f"{len(problemas)} problemas:")
        for p in problemas[:20]:
            print(f"  {p}")
    else:
        print("manifesto valido")
