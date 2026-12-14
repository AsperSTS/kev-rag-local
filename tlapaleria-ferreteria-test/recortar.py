"""Recorta las laminas de lotes en celdas de 1024 px y etiqueta el catalogo.

    python recortar.py

Lee lotes/lote-<lote>.jpg, detecta la rejilla por proyeccion, recorta cada
producto, normaliza el fondo a blanco y escribe celdas/<codigo>.png.
"""

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
LOTES = {
    "12A": {"archivo": "lote-12A.jpg", "rejilla": (2, 6), "rango": (1, 12)},
    "12B": {"archivo": "lote-12B.jpg", "rejilla": (2, 6), "rango": (13, 24)},
    "21C": {"archivo": "lote-21C.jpg", "rejilla": (3, 7), "rango": (25, 45)},
    "21D": {"archivo": "lote-21D.jpg", "rejilla": (3, 7), "rango": (46, 66)},
    "21E": {"archivo": "lote-21E.jpg", "rejilla": (3, 7), "rango": (67, 87)},
    "21F": {"archivo": "lote-21F.jpg", "rejilla": (3, 7), "rango": (88, 108)},
    "21G": {"archivo": "lote-21G.jpg", "rejilla": (3, 7), "rango": (109, 129)},
    "21H": {"archivo": "lote-21H.jpg", "rejilla": (3, 7), "rango": (130, 150)},
    "12C": {"archivo": "lote-12C.jpg", "rejilla": (2, 6), "rango": (151, 162)},
    "21I": {"archivo": "lote-21I.jpg", "rejilla": (3, 7), "rango": (163, 183)},
    "21J": {"archivo": "lote-21J.jpg", "rejilla": (3, 7), "rango": (184, 204)},
}
LADO = 1024
MARGEN = 0.08


def leer_lista():
    """Productos del markdown, con categoria y marca."""
    texto = (HERE / "productos.md").read_text(encoding="utf-8")
    productos, categoria = {}, "sin categoria"
    for linea in texto.splitlines():
        if linea.startswith("### "):
            categoria = linea[4:].strip().lower()
        m = re.match(r"^- \[[ x]\] (\d{3})\. (.+) \(([^()]+)\)$", linea)
        if m:
            numero, nombre, marca = m.groups()
            productos[int(numero)] = (nombre.strip(), marca.strip(), categoria)
    return productos


def bandas(perfil, minimo=30):
    """Tramos contiguos con tinta. Descarta motas mas delgadas que minimo."""
    salida, inicio = [], None
    for i, valor in enumerate(perfil):
        if valor > 0 and inicio is None:
            inicio = i
        elif valor == 0 and inicio is not None:
            salida.append((inicio, i))
            inicio = None
    if inicio is not None:
        salida.append((inicio, len(perfil)))
    salida = [b for b in salida if b[1] - b[0] >= minimo]
    if len(salida) > 1 and salida[0][1] - salida[0][0] < minimo:
        salida.pop(0)
    return salida


def limites(bandas_detectadas, total, esperadas):
    """Cortes entre celdas. Si la deteccion falla, cae a rejilla uniforme."""
    if len(bandas_detectadas) != esperadas:
        return [round(total * i / esperadas) for i in range(esperadas + 1)]
    cortes = [0]
    for (_, fin), (inicio, _) in zip(bandas_detectadas, bandas_detectadas[1:]):
        cortes.append((fin + inicio) // 2)
    cortes.append(total)
    return cortes


def caja(recorte):
    """Caja del producto dentro de la celda, ignorando fondo y sombra suave."""
    gris = np.asarray(recorte.convert("L")).astype(np.int16)
    tinta = gris < 238
    filas, columnas = tinta.sum(1), tinta.sum(0)
    ys = np.flatnonzero(filas >= 5)
    xs = np.flatnonzero(columnas >= 5)
    if len(ys) == 0 or len(xs) == 0:
        return None
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def normalizar(recorte, caja_producto):
    """Producto centrado en lienzo cuadrado, fondo blanco, 1024 px."""
    x0, y0, x1, y1 = caja_producto
    lado = max(x1 - x0, y1 - y0)
    lado = int(lado * (1 + 2 * MARGEN))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    caja_lienzo = (cx - lado // 2, cy - lado // 2, cx + lado // 2, cy + lado // 2)

    lienzo = Image.new("RGB", (lado, lado), "white")
    recorte = recorte.convert("RGB")

    # Pegar con desplazamiento negativo deja que PIL recorte el sobrante.
    lienzo.paste(recorte, (-caja_lienzo[0], -caja_lienzo[1]))

    # Blanco parejo: escala cada canal por el fondo del borde.
    arreglo = np.asarray(lienzo).astype(np.float32)
    borde = np.concatenate([
        arreglo[:4].reshape(-1, 3), arreglo[-4:].reshape(-1, 3),
        arreglo[:, :4].reshape(-1, 3), arreglo[:, -4:].reshape(-1, 3),
    ])
    fondo = np.median(borde, axis=0)
    fondo = np.maximum(fondo, 1)
    arreglo = np.clip(arreglo * (255.0 / fondo), 0, 255)
    arreglo[arreglo.min(axis=2) > 250] = 255
    return Image.fromarray(arreglo.astype(np.uint8)).resize((LADO, LADO), Image.LANCZOS)


def main():
    productos = leer_lista()
    (HERE / "celdas").mkdir(exist_ok=True)
    (HERE / "revision").mkdir(exist_ok=True)
    filas_json = []
    fallas = []

    for lote, config in LOTES.items():
        ruta = HERE / "lotes" / config["archivo"]
        imagen = Image.open(ruta).convert("RGB")
        gris = np.asarray(imagen.convert("L")).astype(np.int16)
        tinta = (gris < 235).astype(np.uint8)
        filas_n, columnas_n = config["rejilla"]
        cortes_y = limites(bandas(tinta.sum(1)), imagen.height, filas_n)
        cortes_x = limites(bandas(tinta.sum(0)), imagen.width, columnas_n)

        inicio, fin = config["rango"]
        indice = 0
        hojas = []
        for f in range(filas_n):
            for c in range(columnas_n):
                numero = inicio + indice
                index = indice
                indice += 1
                nombre, marca, categoria = productos[numero]
                celda = imagen.crop((cortes_x[c], cortes_y[f], cortes_x[c + 1], cortes_y[f + 1]))
                caja_producto = caja(celda)
                if caja_producto is None:
                    fallas.append((numero, "celda vacia"))
                    continue
                final = normalizar(celda, caja_producto)
                codigo = f"P{numero:03d}"
                final.save(HERE / "celdas" / f"{codigo}.png")

                filas_json.append({
                    "codigo": codigo, "nombre": nombre.lower(), "marca": marca,
                    "categoria": categoria, "lote": lote,
                    "fila": f + 1, "columna": c + 1,
                    "archivo": f"celdas/{codigo}.png",
                    "origen": "sintetica", "estado": "listo",
                })
                hojas.append((codigo, final.copy(), index))

        hoja = Image.new("RGB", (LADO * columnas_n // 2, LADO * filas_n // 2), "white")
        dibujo = ImageDraw.Draw(hoja)
        for codigo, imagen_celda, index in hojas:
            f, c = divmod(index, columnas_n)
            x, y = c * (LADO // 2), f * (LADO // 2)
            hoja.paste(imagen_celda.resize((LADO // 2, LADO // 2), Image.LANCZOS), (x, y))
            dibujo.rectangle([x, y, x + 70, y + 18], fill="white")
            dibujo.text((x + 3, y + 3), codigo, fill="black")
        hoja.save(HERE / "revision" / f"{lote}.png")

    (HERE / "productos.jsonl").write_text(
        "\n".join(json.dumps(f, ensure_ascii=False) for f in filas_json) + "\n", encoding="utf-8")

    texto = (HERE / "productos.md").read_text(encoding="utf-8")
    for fila in filas_json:
        numero = fila["codigo"][1:]
        texto = texto.replace(f"- [ ] {numero}.", f"- [x] {numero}.", 1)
    (HERE / "productos.md").write_text(texto, encoding="utf-8")

    print(f"{len(filas_json)} celdas")
    for numero, motivo in fallas:
        print(f"  falla {numero}: {motivo}")


if __name__ == "__main__":
    main()
