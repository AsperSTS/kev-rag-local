"""Graficas con matplotlib a partir de numeros que ya calculo SQL.

Ninguna cifra de una grafica sale del modelo: la herramienta pasa listas y etiquetas
y aqui solo se dibuja. Barras verticales, un color por barra, etiqueta directa en el
pico y una linea de corte tenue a la altura de cada pico. Titulo al centro, en
negritas y TitleCase.
"""

import unicodedata

import matplotlib

matplotlib.use("Agg")  # sin ventana: solo archivos
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

FONDO = "#fbfbfa"
TINTA = "#1a1a1a"
SUAVE = "#8a8a86"
AZUL = "#2f5fd0"
NARANJA = "#e0703a"

# Un color por barra. La segunda paleta va de claro a intenso y se usa cuando el
# orden importa (tramos de precio: mas piezas, mas intenso).
PALETA = ["#2f5fd0", "#3f8ae0", "#37a3b8", "#3fae7a",
          "#e0a23a", "#e0703a", "#8a6fd1", "#c94f6d"]
AZULES = ["#b7c9ee", "#7d9fe0", "#4f79d4", "#2f5fd0"]

MESES = ["ene", "feb", "mar", "abr", "may", "jun",
         "jul", "ago", "sep", "oct", "nov", "dic"]

# Palabras que en TitleCase se quedan en minuscula salvo que abran el titulo.
MENORES = {"de", "del", "la", "las", "el", "los", "por", "para", "en", "y", "o", "u",
           "a", "al", "con", "contra", "un", "una", "que", "se"}
ACRONIMOS = {"pvc", "rh", "sku", "iva", "pdf", "csv"}


def _capitaliza(palabra):
    """Primera letra, sin importar parentesis o comillas delante."""
    for i, caracter in enumerate(palabra):
        if caracter.isalpha():
            return palabra[:i] + caracter.upper() + palabra[i + 1:]
    return palabra


def titulo_case(texto):
    """'Precio por volumen: guante de carnaza' -> 'Precio por Volumen: Guante de Carnaza'."""
    salida = []
    for i, palabra in enumerate(str(texto).split(" ")):
        base = palabra.lower()
        nucleo = _sin_acentos(base).strip(":,.()¿?¡!\"'")
        capitalizar = (i == 0 or nucleo not in MENORES
                       or (salida and salida[-1].endswith(":")))
        if nucleo in ACRONIMOS:
            salida.append(_capitaliza(base).upper())
        elif capitalizar and base:
            salida.append(_capitaliza(base))
        else:
            salida.append(base)
    return " ".join(salida)


def _sin_acentos(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def _numero_corto(valor):
    """Sin decimales cuando el dato es entero; con centavos cuando los trae."""
    if abs(valor - round(valor)) < 0.005:
        return f"{valor:,.0f}"
    return f"{valor:,.2f}"


def _estilo(ax):
    ax.set_facecolor(FONDO)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        ax.spines[lado].set_color("#d8d8d4")
    ax.tick_params(colors=SUAVE, labelsize=10)
    ax.grid(axis="y", color="#eceae6", linewidth=0.8)
    ax.grid(axis="x", visible=False)
    ax.set_axisbelow(True)


def _dinero(valor):
    """Formato corto para ejes: 1.2 M, 840 k."""
    if abs(valor) >= 1_000_000:
        return f"{valor / 1_000_000:.1f} M"
    if abs(valor) >= 1_000:
        return f"{valor / 1_000:.0f} k"
    return f"{valor:.0f}"


def colores_gradiente(cuantos):
    """Del claro al intenso segun el numero de barras."""
    if cuantos <= 1:
        return [AZUL]
    paso = (len(AZULES) - 1) / (cuantos - 1)
    return [AZULES[round(i * paso)] for i in range(cuantos)]


def barras_verticales(ruta, etiquetas, valores, titulo, formato=_numero_corto,
                      colores=None, cortes=True):
    """Una barra vertical por categoria, con su valor en el pico.

    `cortes` dibuja una linea punteada a la altura de cada pico, del color de su
    barra, para comparar de un vistazo sin seguir la cuadricula.
    """
    cuantos = len(etiquetas)
    ancho_fig = min(11.0, max(7.6, 1.55 * cuantos + 4.6))
    fig, ax = plt.subplots(figsize=(ancho_fig, 5.4), dpi=150)
    fig.patch.set_facecolor(FONDO)
    _estilo(ax)

    xs = list(range(cuantos))
    colores = colores or [PALETA[i % len(PALETA)] for i in xs]
    barras = ax.bar(xs, valores, 0.56, color=colores, zorder=2)

    tope = max(valores, default=1) or 1
    for barra, valor in zip(barras, valores):
        if valor <= 0:
            continue
        if cortes:
            ax.axhline(valor, color=barra.get_facecolor(), linewidth=1.0,
                       linestyle=(0, (3, 4)), alpha=0.5, zorder=1)
        ax.text(barra.get_x() + barra.get_width() / 2, valor + tope * 0.025,
                formato(valor), ha="center", va="bottom", fontsize=11,
                fontweight="600", color=TINTA)

    ax.set_xticks(xs)
    ax.set_xticklabels([_capitaliza(e) for e in etiquetas], color=TINTA, fontsize=10)
    ax.set_ylim(0, tope * 1.18)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: formato(v)))
    ax.set_title(titulo_case(titulo), color=TINTA, fontsize=16, fontweight="bold",
                 loc="center", pad=18)
    fig.tight_layout()
    fig.savefig(ruta, facecolor=FONDO)
    plt.close(fig)
    return ruta


def comparativa_barras(ruta, etiquetas, serie_a, serie_b, nombre_a, nombre_b,
                       titulo, unidad="dinero"):
    """Dos barras verticales por categoria (un mes por grupo). Devuelve el PNG."""
    fig, ax = plt.subplots(figsize=(min(11.0, max(7.6, 0.85 * len(etiquetas) + 5.2)), 5.6),
                           dpi=150)
    fig.patch.set_facecolor(FONDO)
    _estilo(ax)

    ancho = 0.38
    xs = list(range(len(etiquetas)))
    bA = ax.bar([x - ancho / 2 for x in xs], serie_a, ancho, color=SUAVE,
                label=nombre_a, zorder=2)
    bB = ax.bar([x + ancho / 2 for x in xs], serie_b, ancho, color=AZUL,
                label=nombre_b, zorder=2)

    formato = _dinero if unidad == "dinero" else _numero_corto
    alto = max(max(serie_a, default=0), max(serie_b, default=0)) or 1
    for barras in (bA, bB):
        for barra in barras:
            valor = barra.get_height()
            if valor <= 0:
                continue
            ax.text(barra.get_x() + barra.get_width() / 2, valor + alto * 0.018,
                    formato(valor), ha="center", va="bottom", fontsize=8.5,
                    color=TINTA)

    ax.set_xticks(xs)
    ax.set_xticklabels(etiquetas, color=TINTA, fontsize=9)
    ax.set_xlim(-0.7, len(etiquetas) - 1 + 0.7)
    ax.set_ylim(0, alto * 1.16)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: formato(v)))
    ax.set_title(titulo_case(titulo), color=TINTA, fontsize=16, fontweight="bold",
                 loc="center", pad=18)
    ax.legend(frameon=False, fontsize=9, loc="upper left", ncols=2)
    fig.tight_layout()
    fig.savefig(ruta, facecolor=FONDO)
    plt.close(fig)
    return ruta
