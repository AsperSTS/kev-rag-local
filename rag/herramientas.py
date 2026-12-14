"""Catalogo de herramientas: cada una sabe su SQL, valida sus parametros y devuelve
un resultado con forma fija. El modelo solo llena parametros; nunca escribe SQL.

    from herramientas import CATALOGO, ejecutar
    r = ejecutar("existencia", {"producto": "cable calibre 12"})
    r["resumen"], r["tabla"], r["grafica"]

Reglas de la casa:
- La consulta esta escrita y probada aqui, con parametros ligados. Nada de SQL libre.
- Toda cifra sale de SQLite o de Python. El modelo no calcula.
- Si un parametro no se entiende, se devuelve la duda como resultado, no se adivina.
"""

import difflib
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

from graficas import MESES, barras_verticales, colores_gradiente, comparativa_barras

HERE = Path(__file__).resolve().parent
DB = HERE / "data" / "inventario.db"
SALIDA = HERE / "data" / "salida"

ALMACENES = ["central", "norte", "sur", "taller", "bodega 2"]
DESCRIPCION_METRICAS = "ventas (dinero), unidades (piezas) o margen (utilidad)"
MESES_LARGOS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# La metrica se traduce aqui, nunca desde el modelo.
EXPRESION = {
    "ventas": "SUM(cantidad * precio_unitario)",
    "unidades": "SUM(cantidad)",
    "margen": "SUM(cantidad * (precio_unitario - costo_unitario))",
}
METRICAS = list(EXPRESION)


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _norm(texto):
    """Minusculas, sin acentos, solo letras, numeros y espacios."""
    texto = unicodedata.normalize("NFD", str(texto).lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9/ ]+", " ", texto).strip()


def _raiz(token):
    """Singular crudo: martillos -> martillo, llaves -> llave, casco -> casco."""
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s"):
        return token[:-1]
    return token


def pesos(valor):
    """Con centavos solo cuando existen: $27, $24.84, $10,530."""
    if abs(valor - round(valor)) < 0.005:
        return f"${valor:,.0f}"
    return f"${valor:,.2f}"


def negrita(texto):
    """Marca que la web pinta en negritas; la terminal la quita con texto_plano."""
    return f"{{bold: {texto}}}"


def texto_plano(texto):
    """Quita las marcas de formato: lo que se imprime en consola."""
    return re.sub(r"\{bold:\s*([^}]+)\}", r"\1", texto)


def _archivo_salida(prefijo):
    """PNG unico por respuesta: dos preguntas no comparten archivo ni cache."""
    SALIDA.mkdir(parents=True, exist_ok=True)
    return SALIDA / f"{prefijo}-{time.time_ns()}.png"


def _limpiar_salida(maximo=80):
    """Deja los ultimos PNG y borra los viejos. Sin esto la carpeta crece sola."""
    try:
        archivos = sorted(SALIDA.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        for viejo in archivos[maximo:]:
            viejo.unlink(missing_ok=True)
    except OSError:
        pass


DOMINIO_COMPARATIVA = re.compile(
    r"\b(venta|vend|ingres|factur|margen|utilidad|pieza|unidad|producto|mes(?:es)?|"
    r"anos?|anios?|trimestre|semana|compar|contra|vs|pasado|anterior|presupuesto|costo|ganancia)",
    re.I)


def revisar_dominio(nombre, pregunta):
    """Frena una herramienta cuando la pregunta no es de su tema.

    Kev siempre elige una de cuatro, asi que "quien gano el mundial" cae en
    comparativa y compararia ventas. Antes de ejecutar, la pregunta tiene que
    traer al menos una senal del dominio. Devuelve el aviso o None.
    """
    if nombre == "comparativa" and not DOMINIO_COMPARATIVA.search(_norm(pregunta)):
        return ("No veo que la pregunta sea de ventas. Dime qué producto o métrica "
                "comparar y entre qué periodos.")
    return None


def plural(unidad, cuantos):
    """'pieza(s)' queda feo: piezas, pares, metros, tramos, juegos."""
    return unidad if cuantos == 1 else unidad + ("s" if unidad[-1] in "aeo" else "es")


def etiqueta_tramo(desde, unidad):
    """'500+' no dice nada: 'Más de 500 piezas'."""
    if desde <= 1:
        return "Precio de lista"
    return f"Más de\n{desde} {plural(unidad, desde)}"


def visible(nombre):
    """Quita la unidad del nombre: 'cable calibre 12 (metro)' -> 'cable calibre 12'.

    La unidad ya se dice aparte ("720 metros de..."), repetirla en el nombre suena a
    ficha de almacen y no a respuesta.
    """
    return re.sub(r"\s*\([^)]*\)\s*$", "", nombre)


def _conectar():
    return sqlite3.connect(DB)


def _salida(herramienta, params, resumen, tabla=None, grafica=None, fuente="", error=None):
    return {"herramienta": herramienta, "params": params, "resumen": resumen, "tabla": tabla,
            "grafica": grafica, "fuente": fuente, "error": error}


def _producto(con, herramienta, params):
    """(codigo, nombre, None) o (None, None, resultado) si no hay o hay duda.

    No se adivina: si dos productos empatan, se devuelven los candidatos y el usuario
    elige. Determinista y comprobable.
    """
    termino = params["producto"]
    buscado = _norm(termino)
    filas = con.execute("SELECT codigo, nombre FROM productos").fetchall()

    def duda(mensaje, candidatos):
        tabla = {"columnas": ["coincidencias"], "filas": [[c] for c in candidatos]} if candidatos else None
        return None, None, _salida(herramienta, params, mensaje, tabla, error="aclaracion")

    for codigo, nombre in filas:
        if _norm(codigo) == buscado:
            return codigo, nombre, None
    if not buscado:
        return duda("Me falta el producto. ¿Cuál de estos es?", [n for _, n in filas[:3]])

    raices = {_raiz(t) for t in buscado.split()}
    puntajes = []
    for codigo, nombre in filas:
        limpio = " ".join(_raiz(t) for t in _norm(nombre).split())
        solape = len(raices & set(limpio.split())) / len(raices)
        ratio = difflib.SequenceMatcher(None, " ".join(_raiz(t) for t in buscado.split()), limpio).ratio()
        puntajes.append((0.60 * solape + 0.25 * ratio + 0.15 * (limpio in buscado or buscado in limpio),
                         codigo, nombre))
    puntajes.sort(reverse=True)

    mejor = puntajes[0][0]
    empatados = mejor - puntajes[1][0] < 0.06 if len(puntajes) > 1 else False
    if mejor < 0.30 or empatados:
        return duda("No encontré ese producto. ¿Cuál de estos es?", [n for _, _, n in puntajes[:3]])
    return puntajes[0][1], puntajes[0][2], None


def _almacen(termino):
    buscado = _norm(termino).replace("el ", "").replace("la ", "").strip()
    if buscado in ALMACENES:
        return buscado
    cercano = difflib.get_close_matches(buscado, ALMACENES, n=1, cutoff=0.7)
    return cercano[0] if cercano else None


def canonico(termino):
    """Nombre canonico del producto que escribio el modelo ("martillos" -> su nombre)."""
    con = _conectar()
    try:
        codigo, nombre, _ = _producto(con, "consulta", {"producto": termino})
        return nombre
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Herramientas
# ---------------------------------------------------------------------------

def existencia(con, producto, almacen=None):
    """Cuanto hay de un producto, por almacen."""
    params = {"producto": producto, "almacen": almacen}
    codigo, nombre, duda = _producto(con, "existencia", params)
    if duda:
        return duda

    almacen = _almacen(almacen) if almacen else None
    sql = "SELECT almacen, cantidad FROM existencias WHERE codigo = ?"
    args = [codigo]
    if almacen:
        sql += " AND almacen = ?"
        args.append(almacen)
    filas = con.execute(sql + " ORDER BY cantidad DESC", args).fetchall()

    if not filas:
        donde = [a for (a,) in con.execute("SELECT almacen FROM existencias WHERE codigo = ?", [codigo])]
        return _salida("existencia", params,
                       f"{nombre} no se guarda en {almacen}. Lo encuentras en "
                       f"{', '.join(donde)}.", error="aclaracion")

    total = sum(c for _, c in filas)
    unidad = con.execute("SELECT unidad FROM productos WHERE codigo = ?", [codigo]).fetchone()[0]
    nombre = visible(nombre)
    if len(filas) == 1:
        almacen_unico, cantidad_unica = filas[0]
        if cantidad_unica == 0:
            resumen = f"En {almacen_unico} no hay {nombre}."
        else:
            resumen = (f"En {almacen_unico} hay "
                       f"{negrita(f'{cantidad_unica} {plural(unidad, cantidad_unica)}')} "
                       f"de {nombre}.")
    elif total == 0:
        resumen = f"Ahora mismo no hay {nombre} en ningún almacén."
    else:
        con_stock = [(a, c) for a, c in filas if c > 0]
        resumen = (f"Tienes {negrita(f'{total} {plural(unidad, total)}')} de {nombre}. "
                   "Así se reparten: "
                   + ", ".join(f"{c} en {a}" for a, c in con_stock) + ".")

    grafica = None
    if len(filas) > 1:
        ruta = _archivo_salida("existencias")
        barras_verticales(ruta, [a for a, _ in filas], [c for _, c in filas],
                          f"Existencias de {nombre}")
        _limpiar_salida()
        grafica = {"archivo": str(ruta), "titulo": f"Existencias de {nombre}"}

    return _salida("existencia", params, resumen,
                   {"columnas": ["almacen", "cantidad"], "filas": [[a, c] for a, c in filas]},
                   grafica, "existencias y productos")


def dias_vacaciones(anios):
    """Regla de la politica de RH, en Python y no en el modelo.

    12 dias el primer anio y 2 mas por cada anio adicional hasta 20. A partir del
    quinto anio, 2 dias mas cada cinco: 22 a los 6, 24 a los 11, 26 a los 16.
    """
    anios = int(anios)
    if anios < 1:
        return 0
    if anios <= 5:
        return 12 + 2 * (anios - 1)
    return 20 + 2 * ((anios - 5 + 4) // 5)


def vacaciones(con, anios):
    """Dias de vacaciones por antiguedad. La cifra sale de esta funcion."""
    params = {"anios": anios}
    try:
        anios = int(anios)
    except (TypeError, ValueError):
        return _salida("vacaciones", params, "Necesito los años cumplidos.", error="aclaracion")
    if anios < 0 or anios > 60:
        return _salida("vacaciones", params,
                       "Dime una antigüedad entre 0 y 60 años.", error="aclaracion")

    dias = dias_vacaciones(anios)
    if anios == 0:
        resumen = ("Todavía no cumples un año completo, así que por ahora no se generan "
                   "días de vacaciones.")
    else:
        resumen = (f"Con {anios} {'año cumplido' if anios == 1 else 'años cumplidos'} "
                   f"te tocan {negrita(f'{dias} días')} de vacaciones. Son 12 el primer año "
                   "y 2 más por cada año adicional hasta 20; después, 2 más cada cinco años.")
    hitos = [(1, 12), (2, 14), (3, 16), (4, 18), (5, 20), (6, 22), (11, 24), (16, 26)]
    tabla = {"columnas": ["antigüedad", "días"],
             "filas": [[f"{a} año" + ("" if a == 1 else "s"), d] for a, d in hitos]}
    return _salida("vacaciones", params, resumen, tabla, None, "Vacaciones (politica de RH)")


def precio(con, producto, cantidad=None):
    """Precio de lista y tramos de mayoreo."""
    params = {"producto": producto, "cantidad": cantidad}
    codigo, nombre, duda = _producto(con, "precio", params)
    if duda:
        return duda

    lista, unidad = con.execute(
        "SELECT precio_lista, unidad FROM productos WHERE codigo = ?", [codigo]).fetchone()
    tramos = con.execute("SELECT min_cantidad, precio FROM tramos_mayoreo WHERE codigo = ? "
                         "ORDER BY min_cantidad", [codigo]).fetchall()
    nombre = visible(nombre)

    aplicable = tramos[0]
    if cantidad:
        aplicable = max((t for t in tramos if t[0] <= cantidad), key=lambda t: t[0], default=tramos[0])

    if cantidad:
        total = aplicable[1] * cantidad
        resumen = (f"Te llevas {cantidad} {plural(unidad, cantidad)} de {nombre} a "
                   f"{negrita(pesos(aplicable[1]))} cada {unidad}: "
                   f"{negrita(pesos(total))} en total.")
        ahorro = (lista - aplicable[1]) * cantidad
        if ahorro > 0.005:
            descuento = (lista - aplicable[1]) / lista * 100
            resumen += (f" De lista saldría en {pesos(lista)}, así que ahorras "
                        f"{pesos(ahorro)} ({descuento:.0f}%).")
        else:
            resumen += " Ese ya es el precio de lista, sin descuento."
    else:
        resumen = (f"El precio de lista de {nombre} es {negrita(pesos(lista))} por {unidad}. "
                   f"Si compras {tramos[-1][0]} {plural(unidad, tramos[-1][0])} o más, "
                   f"te sale a {pesos(tramos[-1][1])} cada {unidad}.")

    SALIDA.mkdir(parents=True, exist_ok=True)
    ruta = _archivo_salida("precios")
    etiquetas = [etiqueta_tramo(desde, unidad) for desde, _ in tramos]
    barras_verticales(ruta, etiquetas, [p for _, p in tramos],
                      f"Precio por volumen: {nombre}",
                      colores=colores_gradiente(len(tramos)))
    _limpiar_salida()

    return _salida("precio", params, resumen,
                   {"columnas": ["desde cantidad", "precio unitario"],
                    "filas": [[desde, pesos(p)] for desde, p in tramos]},
                   {"archivo": str(ruta), "titulo": f"Precio por volumen: {nombre}"},
                   "productos y tramos de mayoreo")


def comparativa(con, metrica="ventas", anio_a=None, anio_b=None, mes=None, producto=None):
    """Compara una metrica entre dos anios con el mismo corte de meses."""
    params = {"metrica": metrica, "anio_a": anio_a, "anio_b": anio_b,
              "mes": mes, "producto": producto}
    metrica = _norm(metrica)
    if metrica not in EXPRESION:
        return _salida("comparativa", params,
                       f"No manejo la métrica '{metrica}'. Opciones: {', '.join(METRICAS)}.",
                       error="aclaracion")

    # Disponibilidad y ultimo mes con datos, en una sola consulta.
    ultimos = dict(con.execute(
        "SELECT strftime('%Y', fecha), MAX(CAST(strftime('%m', fecha) AS INTEGER)) "
        "FROM ventas GROUP BY 1"))
    disponibles = sorted(int(a) for a in ultimos)
    anio_a = int(anio_a) if anio_a else disponibles[-1]
    anio_b = int(anio_b) if anio_b else disponibles[-2]

    if anio_a == anio_b:
        return _salida("comparativa", params, "Los dos años son el mismo; dime cuáles comparar.",
                       error="aclaracion")
    faltan = [a for a in (anio_a, anio_b) if str(a) not in ultimos]
    if faltan:
        return _salida("comparativa", params,
                       f"No hay ventas de {', '.join(map(str, faltan))}. "
                       f"Solo hay: {', '.join(map(str, disponibles))}.", error="aclaracion")

    codigo = None
    if producto:
        codigo, nombre_producto, duda = _producto(con, "comparativa", params)
        if duda:
            return duda
        nombre_producto = visible(nombre_producto)
    else:
        nombre_producto = ""

    # Mismo corte: se corta en el ultimo mes que existe en los dos anios, para no
    # comparar un anio completo contra uno en curso.
    if mes:
        primero = ultimo = int(mes)
    else:
        primero, ultimo = 1, min(int(ultimos[str(anio_a)]), int(ultimos[str(anio_b)]))

    sql = (f"SELECT CAST(strftime('%m', fecha) AS INTEGER), strftime('%Y', fecha), "
           f"{EXPRESION[metrica]} FROM ventas WHERE strftime('%Y', fecha) IN (?, ?) "
           f"AND CAST(strftime('%m', fecha) AS INTEGER) BETWEEN ? AND ?")
    args = [str(anio_a), str(anio_b), primero, ultimo]
    if codigo:
        sql += " AND codigo = ?"
        args.append(codigo)

    por_mes = {}
    for numero, anio, valor in con.execute(sql + " GROUP BY 1, 2", args):
        por_mes.setdefault(numero, {})[int(anio)] = valor or 0
    meses = sorted(por_mes)
    if not meses:
        return _salida("comparativa", params, "No hay ventas en ese periodo.", error="aclaracion")

    a = [por_mes[m].get(anio_a, 0) or 0 for m in meses]
    b = [por_mes[m].get(anio_b, 0) or 0 for m in meses]
    total_a, total_b = sum(a), sum(b)
    formato = (lambda v: f"{v:,.0f}") if metrica == "unidades" else pesos

    if not total_b:
        comparacion = f"en {anio_b} no hubo {sujeto}"
    else:
        cambio = (total_a - total_b) / total_b * 100
        if abs(cambio) < 0.05:
            comparacion = f"prácticamente lo mismo que en {anio_b} ({formato(total_b)})"
        else:
            comparacion = (f"{abs(cambio):.1f}% {'más' if cambio > 0 else 'menos'} "
                           f"que en {anio_b} ({formato(total_b)})")

    rango = (MESES_LARGOS[primero - 1] if primero == ultimo
             else f"{MESES_LARGOS[primero - 1]} a {MESES_LARGOS[ultimo - 1]}")
    arranque = (f"En {MESES_LARGOS[primero - 1]}" if primero == ultimo
                else f"De {MESES_LARGOS[primero - 1]} a {MESES_LARGOS[ultimo - 1]}")
    sujeto = {"ventas": "las ventas", "unidades": "las unidades vendidas",
              "margen": "el margen"}[metrica]
    verbo = "sumó" if metrica == "margen" else "sumaron"
    de_quien = f" de {nombre_producto}" if codigo else ""
    sufijo = f" de {nombre_producto}" if codigo else ""
    resumen = (f"{arranque}, {sujeto}{de_quien} en {anio_a} {verbo} "
               f"{negrita(formato(total_a))}: {comparacion}.")

    def diferencia(m):
        base = por_mes[m].get(anio_b, 0)
        return f"{(por_mes[m].get(anio_a, 0) - base) / base * 100:+.0f}%" if base else "-"

    tabla = {"columnas": ["mes", str(anio_b), str(anio_a), "diferencia"],
             "filas": [[MESES[m - 1], formato(por_mes[m].get(anio_b, 0) or 0),
                        formato(por_mes[m].get(anio_a, 0) or 0), diferencia(m)] for m in meses]}

    SALIDA.mkdir(parents=True, exist_ok=True)
    ruta = _archivo_salida("comparativa")
    comparativa_barras(ruta, [MESES[m - 1] for m in meses], b, a, str(anio_b), str(anio_a),
                       f"{metrica.capitalize()}{sufijo}: {anio_a} contra {anio_b}",
                       unidad="unidades" if metrica == "unidades" else "dinero")
    _limpiar_salida()

    return _salida("comparativa", params, resumen, tabla,
                   {"archivo": str(ruta), "titulo": f"{metrica.capitalize()}: {anio_a} contra {anio_b}"},
                   f"tabla ventas, {rango} de {anio_b} y {anio_a}")


# ---------------------------------------------------------------------------
# Catalogo
# ---------------------------------------------------------------------------

CATALOGO = {
    "existencia": {
        "descripcion": "Cuanto hay de un producto en los almacenes, cuanto queda, si hay en stock",
        "params": {
            "producto": {"tipo": "texto", "descripcion": "nombre o codigo", "opcional": False},
            "almacen": {"tipo": "texto", "descripcion": "almacen", "opciones": ALMACENES,
                        "opcional": True},
        },
        "ejemplo": '{"producto": "cable calibre 12", "almacen": null}',
        "funcion": existencia,
    },
    "precio": {
        "descripcion": "Cuanto cuesta un producto, precio de lista, descuento por mayoreo, "
                       "precio por volumen",
        "params": {
            "producto": {"tipo": "texto", "descripcion": "nombre o codigo", "opcional": False},
            "cantidad": {"tipo": "entero", "descripcion": "cuantas piezas va a comprar",
                         "opcional": True},
        },
        "ejemplo": '{"producto": "guante de carnaza", "cantidad": 200}',
        "funcion": precio,
    },
    "vacaciones": {
        "descripcion": "Dias de vacaciones por antiguedad: cuantos dias me tocan si llevo N anios",
        "params": {
            "anios": {"tipo": "entero", "descripcion": "anios cumplidos de antiguedad",
                      "opcional": False},
        },
        "ejemplo": '{"anios": 4}',
        "funcion": vacaciones,
    },
    "comparativa": {
        "descripcion": "Comparar ventas, unidades o margen entre dos anios, "
                       "como nos fue este anio contra el anterior",
        "params": {
            "metrica": {"tipo": "opcion", "opciones": METRICAS, "por_defecto": "ventas",
                        "descripcion": DESCRIPCION_METRICAS, "opcional": False},
            "anio_a": {"tipo": "entero", "descripcion": "anio que se evalua", "opcional": True},
            "anio_b": {"tipo": "entero", "descripcion": "anio contra el que se compara",
                       "opcional": True},
            "mes": {"tipo": "entero", "descripcion": "1 a 12, vacio para todo el anio",
                    "opcional": True},
            "producto": {"tipo": "texto", "descripcion": "limita a un producto", "opcional": True},
        },
        "ejemplo": '{"metrica": "ventas", "anio_a": null, "anio_b": null, "mes": null, "producto": null}',
        "funcion": comparativa,
    },
}


def prompt_parametros(nombre, pregunta, hoy):
    """Instruccion corta: cada token aqui se paga en el prefill de la respuesta.

    Formato compacto a proposito: el modelo solo necesita campos, tipos y un ejemplo.
    """
    herramienta = CATALOGO[nombre]
    campos = []
    for campo, reglas in herramienta["params"].items():
        detalle = ""
        if reglas.get("opciones"):
            detalle = "|".join(reglas["opciones"])
        elif reglas.get("por_defecto"):
            detalle = f"por defecto {reglas['por_defecto']}"
        marca = "" if reglas.get("opcional") else "!"
        campos.append(f"{campo}={reglas['tipo']}" + (f"({detalle})" if detalle else "") + marca)

    return (f"{nombre}: {herramienta['descripcion']}. Hoy {hoy}.\n"
            f"Campos (! = obligatorio): {', '.join(campos)}\n"
            f"Ejemplo: {herramienta['ejemplo']}\n"
            f'Pregunta: "{pregunta}"\n'
            "Responde solo el JSON.")


def validar(nombre, params):
    """Revisa tipos y opciones. Devuelve (params limpios, error)."""
    limpio = {}
    for campo, reglas in CATALOGO[nombre]["params"].items():
        valor = params.get(campo)
        if valor in (None, "", "null", "None"):
            if reglas.get("por_defecto"):
                limpio[campo] = reglas["por_defecto"]
            elif reglas.get("opcional"):
                limpio[campo] = None
            else:
                return None, f"falta el parametro {campo}"
            continue
        if reglas["tipo"] == "entero":
            try:
                limpio[campo] = int(float(valor))
            except (TypeError, ValueError):
                return None, f"{campo} debe ser un numero entero"
        elif reglas["tipo"] == "opcion":
            if _norm(valor) not in reglas["opciones"]:
                return None, f"{campo} debe ser uno de {reglas['opciones']}"
            limpio[campo] = _norm(valor)
        else:
            limpio[campo] = str(valor).strip()
    return limpio, None


def ejecutar(nombre, params):
    """Valida y corre una herramienta. Nunca lanza: el error viene en el resultado."""
    if nombre not in CATALOGO:
        return _salida(nombre, params, f"herramienta desconocida: {nombre}", error="herramienta")
    limpio, error = validar(nombre, params)
    if error:
        return _salida(nombre, params, f"parametros invalidos: {error}", error="parametros")
    con = _conectar()
    try:
        return CATALOGO[nombre]["funcion"](con, **limpio)
    finally:
        con.close()


def criterios_para_router():
    """Lo que Kev evalua como opciones: una descripcion por herramienta."""
    criterios = {"politica": "Politicas internas: vacaciones, gastos, incapacidades, "
                             "presupuesto, compras, comite"}
    criterios.update({nombre: h["descripcion"] for nombre, h in CATALOGO.items()
                      if nombre != "vacaciones"})
    return criterios


PALABRAS_NUMERO = ("un", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete",
                   "ocho", "nueve", "diez", "once", "doce", "quince", "veinte")


def redirigir(herramienta, pregunta):
    """Kev ve 'vacaciones' como politica. Si piden la cuenta con antiguedad, se
    manda a la herramienta determinista; la cifra no la calcula el modelo."""
    if herramienta != "politica":
        return herramienta
    texto = _norm(pregunta)
    if "vacacion" not in texto or "prima" in texto:
        return herramienta
    if not re.search(r"\bcuant[oa]s? dias\b", texto):
        return herramienta
    if not re.search(r"\banos?\b|\banios?\b|antiguedad|llevo", texto):
        return herramienta
    if not (re.search(r"\d", texto) or any(p in texto.split() for p in PALABRAS_NUMERO)):
        return herramienta
    return "vacaciones"


if __name__ == "__main__":
    for nombre in CATALOGO:
        print(f"\n== {nombre}")
        print(prompt_parametros(nombre, "pregunta de ejemplo", "2026-12-11"))
