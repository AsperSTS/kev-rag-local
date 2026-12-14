"""Genera la base SQLite de inventario y ventas que consultan las herramientas.

    python rag/datos.py            # crea rag/data/inventario.db si no existe
    python rag/datos.py --forzar   # la regenera

Todo es deterministico (semilla fija): el mismo archivo, byte por byte, en cada
maquina. Los datos son sinteticos y sin sentido comercial, pero con la forma de un
negocio chico de suministro industrial para que las preguntas tengan respuesta.

Tablas:
    productos        codigo, nombre, categoria, unidad, precio_lista
    tramos_mayoreo   codigo, min_cantidad, precio      (precio por pieza segun volumen)
    existencias      codigo, almacen, cantidad, actualizado
    ventas           fecha, codigo, cantidad, precio_unitario, costo_unitario, canal, cliente
"""

import argparse
import random
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "data" / "inventario.db"

ALMACENES = ["central", "norte", "sur", "taller", "bodega 2"]
CANALES = ["mostrador", "mayoreo", "distribuidor"]
DESCUENTO_CANAL = {"mostrador": 1.00, "mayoreo": 0.92, "distribuidor": 0.82}

# (codigo, nombre, categoria, unidad, precio de lista)
PRODUCTOS = [
    ("TOR-001", "tornillo hexagonal 1/4", "tornilleria", "pieza", 2.50),
    ("TOR-002", "tornillo hexagonal 3/8", "tornilleria", "pieza", 4.80),
    ("TOR-003", "tuerca de seguridad 1/4", "tornilleria", "pieza", 1.90),
    ("TOR-004", "arandela plana 3/8", "tornilleria", "pieza", 0.80),
    ("TOR-005", "pija para madera 2 pulgadas", "tornilleria", "pieza", 1.20),
    ("ELE-001", "cable calibre 12 (metro)", "electrico", "metro", 18.50),
    ("ELE-002", "cable calibre 10 (metro)", "electrico", "metro", 27.00),
    ("ELE-003", "contacto doble polarizado", "electrico", "pieza", 62.00),
    ("ELE-004", "apagador sencillo", "electrico", "pieza", 41.00),
    ("ELE-005", "cinta aislante negra", "electrico", "pieza", 23.00),
    ("PLO-001", "tubo pvc 1/2 (tramo)", "plomeria", "tramo", 74.00),
    ("PLO-002", "codo pvc 1/2 90 grados", "plomeria", "pieza", 8.50),
    ("PLO-003", "pegamento pvc 250 ml", "plomeria", "pieza", 95.00),
    ("PLO-004", "valvula de paso 1/2", "plomeria", "pieza", 118.00),
    ("SEG-001", "guante de carnaza", "seguridad", "par", 87.00),
    ("SEG-002", "lente de seguridad claro", "seguridad", "pieza", 54.00),
    ("SEG-003", "casco industrial", "seguridad", "pieza", 265.00),
    ("SEG-004", "tapones auditivos (par)", "seguridad", "par", 12.00),
    ("SEG-005", "chaleco reflejante", "seguridad", "pieza", 149.00),
    ("HER-001", "martillo de una libra", "herramienta", "pieza", 238.00),
    ("HER-002", "desarmador de cruz", "herramienta", "pieza", 96.00),
    ("HER-003", "juego de llaves allen", "herramienta", "juego", 315.00),
    ("HER-004", "flexometro 5 metros", "herramienta", "pieza", 132.00),
    ("HER-005", "alicate de presion", "herramienta", "pieza", 289.00),
]

# El año 2026 viene mejor que 2025: +14% en unidades en promedio.
CRECIMIENTO_2026 = 1.14


def crear(forzar=False):
    if DB.exists() and not forzar:
        return DB
    DB.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()

    rnd = random.Random(7)
    con = sqlite3.connect(DB)
    con.executescript("""
        CREATE TABLE productos (
            codigo TEXT PRIMARY KEY, nombre TEXT NOT NULL, categoria TEXT NOT NULL,
            unidad TEXT NOT NULL, precio_lista REAL NOT NULL);
        CREATE TABLE tramos_mayoreo (
            codigo TEXT NOT NULL, min_cantidad INTEGER NOT NULL, precio REAL NOT NULL,
            PRIMARY KEY (codigo, min_cantidad));
        CREATE TABLE existencias (
            codigo TEXT NOT NULL, almacen TEXT NOT NULL, cantidad INTEGER NOT NULL,
            actualizado TEXT NOT NULL, PRIMARY KEY (codigo, almacen));
        CREATE TABLE ventas (
            id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, codigo TEXT NOT NULL,
            cantidad INTEGER NOT NULL, precio_unitario REAL NOT NULL,
            costo_unitario REAL NOT NULL, canal TEXT NOT NULL, cliente TEXT NOT NULL);
        CREATE INDEX idx_ventas_fecha ON ventas (fecha);
        CREATE INDEX idx_ventas_codigo ON ventas (codigo);
    """)

    con.executemany("INSERT INTO productos VALUES (?,?,?,?,?)", PRODUCTOS)

    # Mayoreo: 1-49 lista, 50-199 -8%, 200-499 -15%, 500+ -22%.
    tramos = []
    for codigo, _, _, _, precio in PRODUCTOS:
        for minimo, factor in ((1, 1.00), (50, 0.92), (200, 0.85), (500, 0.78)):
            tramos.append((codigo, minimo, round(precio * factor, 2)))
    con.executemany("INSERT INTO tramos_mayoreo VALUES (?,?,?)", tramos)

    # Existencias: la central siempre tiene, las demas a veces.
    existencias = []
    for codigo, *_ in PRODUCTOS:
        for almacen in ALMACENES:
            if almacen != "central" and rnd.random() < 0.2:
                continue  # ese producto no se guarda ahi
            cantidad = rnd.choice([0, 0, 12, 40, 85, 160, 230, 480, 1200])
            if almacen == "central":
                cantidad = max(cantidad, 120)
            existencias.append((codigo, almacen, cantidad, "2026-12-10"))
    con.executemany("INSERT INTO existencias VALUES (?,?,?,?)", existencias)

    # Ventas: enero 2025 a noviembre 2026, con estacionalidad y crecimiento.
    ventas = []
    cliente = 0
    for anio in (2025, 2026):
        for mes in range(1, 13):
            if anio == 2026 and mes > 11:
                continue  # diciembre 2026 todavia no ocurre
            factor_anio = CRECIMIENTO_2026 if anio == 2026 else 1.0
            factor_mes = 1.25 if mes in (3, 6, 9, 11) else (0.8 if mes in (1, 2) else 1.0)
            for codigo, _, _, _, precio in PRODUCTOS:
                renglones = rnd.randint(3, 9)
                for _ in range(renglones):
                    dia = rnd.randint(1, 28)
                    canal = rnd.choices(CANALES, weights=[5, 3, 1])[0]
                    cantidad = int(rnd.randint(5, 120) * factor_anio * factor_mes)
                    precio_unit = round(precio * DESCUENTO_CANAL[canal] * rnd.uniform(0.97, 1.03), 2)
                    costo_unit = round(precio * 0.62, 2)
                    cliente += 1
                    ventas.append((
                        f"{anio:04d}-{mes:02d}-{dia:02d}", codigo, cantidad, precio_unit,
                        costo_unit, canal, f"cliente {cliente % 180 + 1:03d}",
                    ))
    con.executemany(
        "INSERT INTO ventas (fecha, codigo, cantidad, precio_unitario, costo_unitario, canal, cliente) "
        "VALUES (?,?,?,?,?,?,?)", ventas)

    con.commit()
    con.close()
    return DB


def resumen():
    """Conteo por tabla, para comprobar que la base se genero bien."""
    con = sqlite3.connect(DB)
    salida = {}
    for tabla in ("productos", "tramos_mayoreo", "existencias", "ventas"):
        salida[tabla] = con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
    rango = con.execute("SELECT MIN(fecha), MAX(fecha) FROM ventas").fetchone()
    con.close()
    salida["fechas"] = f"{rango[0]} a {rango[1]}"
    return salida


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Crea la base sintetica de inventario.")
    ap.add_argument("--forzar", action="store_true", help="regenera aunque exista")
    args = ap.parse_args()
    crear(args.forzar)
    print(f"{DB}")
    for clave, valor in resumen().items():
        print(f"  {clave:16} {valor}")
