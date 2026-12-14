<div align="center">

# RAG Local con Kev

**Asistente de negocio que corre en tu equipo, sin conexión.** Las cifras salen de la base de datos; el modelo solo redacta.

![Python](https://img.shields.io/badge/Python-conda-3776AB?logo=python&logoColor=white)
![Modelo](https://img.shields.io/badge/modelo-local-2ea44f)
![Licencia](https://img.shields.io/badge/licencia-MIT-blue)

<img src="screenshots/ventas.jpg" width="92%" alt="Comparativo de ventas">

<table>
  <tr>
    <td width="33%"><img src="screenshots/inicio.jpg" alt="Inicio"></td>
    <td width="33%"><img src="screenshots/inventario.jpg" alt="Consulta de inventario"></td>
    <td width="33%"><img src="screenshots/politicas.jpg" alt="Consulta de políticas"></td>
  </tr>
</table>

<sub>Capturas con datos de una empresa ficticia.</sub>

</div>

> Asistente local para consultas de empresa. Sin internet, sin API, todo en tu Mac.

Preguntas sobre una empresa (politicas internas, inventario, ventas) contestadas en la Mac
sin internet ni API.

```
pregunta
   |
   v
Kev-0.8B  elige la herramienta          ~250 ms, probabilidades calibradas
   |
   +-- politica    -> embeddings traen 3 fragmentos -> Qwen redacta
   +-- existencia  -> Qwen llena {producto, almacen} -> SQL fijo -> tabla y grafica
   +-- precio      -> Qwen llena {producto, cantidad} -> SQL fijo -> tabla y grafica
   +-- comparativa -> Qwen llena {metrica, anios}     -> SQL fijo -> tabla y grafica
```

La cifra que ve el usuario siempre sale de SQLite o de Python. El modelo elige y
traduce la pregunta a parametros; no calcula, no escribe SQL y no dibuja.

## Requisitos

- Mac con Apple Silicon y ~12 GB libres para los modelos (Qwen 9B 4-bit, embeddings e5).
- Entorno conda `kev`.
- [Kev](https://github.com/jaredpalmer/kev) clonado dentro de este directorio (`git clone https://github.com/jaredpalmer/kev kev`). Es un repo aparte y no se versiona aquí.
- Los pesos se descargan a `tools/models/` y no se incluyen en el repositorio.

## Como se corre

Todo desde la raíz del repositorio con el python del entorno conda `kev`.

```bash
# asistente completo: enruta, extrae parametros, ejecuta la herramienta
./rag/asistente.sh "cuanto cable calibre 12 hay en el norte?"
./rag/asistente.sh "como nos fue este anio contra el anterior?"
./rag/asistente.sh "cuanto cuestan 200 guantes de carnaza?"

# solo politicas (RAG puro, sin herramientas)
./rag/run.sh "quien autoriza una compra de 80 mil pesos?"

# sin cargar el modelo de 6 GB: solo enrutado
./rag/asistente.sh --no-llm "hay martillos en la bodega 2?"

# fijar herramienta y parametros a mano (util para depurar)
./rag/asistente.sh --herramienta comparativa \
    --params '{"metrica":"unidades","mes":11}' "..."

# varias preguntas en un proceso
./rag/asistente.sh --lote /tmp/preguntas.txt --json /tmp/salida.json

# medir: enrutado, parametros y resultado
python rag/eval_herramientas.py            # completo, ~2.5 min
python rag/eval_herramientas.py --solo-router   # 4 s

# UI local: http://127.0.0.1:8765
./rag/servidor.sh --abrir
```

La UI escucha en `127.0.0.1:8765`. Para verla desde otro equipo de la red:
`./rag/servidor.sh --host 0.0.0.0` y entra a `http://IP-DE-LA-MAC:8765`. Sin login,
solo en una red de confianza.

## Pruebas

```bash
python -m unittest discover -s rag/tests -v
```

38 pruebas del nucleo: deteccion de hardware, rutas de modelos, validacion de
parametros, freno de dominio, sesiones, regla de vacaciones, SQL y graficas unicas.
No cargan modelos ni tocan la red.

## Conversacion

El servidor recuerda el ultimo turno por sesion (1 hora, 200 sesiones). Un
seguimiento hereda lo que la pregunta no repite:

- "cuanto cable hay en el norte?" y luego "y en el sur?" cambia el almacen, conserva el producto.
- "y cuanto cuesta?" cambia de existencia a precio sin perder el producto.
- "y 500?" cambia la cantidad y conserva producto.
- En politicas, "y si llevo 6?" usa la pregunta anterior para recuperar y redactar.

La UI manda un id de `localStorage`; el boton "Nueva" lo borra. La API directa
debe mandar `sesion`. El CLI y `--lote` no guardan memoria entre preguntas.

## Modelos

Los pesos no viven en `~/.cache/huggingface`. `rag/entorno.py` fija `HF_HOME` y
`HF_HUB_CACHE` en `tools/models/hf/hub`, asi que transformers, mlx-lm y el cargador
de Kev resuelven sus ids contra la copia del proyecto. Si un modelo falta, se
descarga ahi, no fuera.

```bash
python rag/config.py                       # muestra la ruta de modelos
RAG_MODELOS=/otra/ruta ./rag/asistente.sh  # cambia la raiz
HF_HUB_OFFLINE=1 ./rag/run.sh "..."        # prohibe la red
```

## Piezas

| Archivo | Que hace |
|---|---|
| `rag/asistente.py` | flujo completo: Kev, extraccion de parametros, ejecucion, eventos |
| `rag/herramientas.py` | catalogo: SQL fijo, validacion de parametros, resolucion de nombres |
| `rag/datos.py` | genera `rag/data/inventario.db`, sintetico y deterministico |
| `rag/graficas.py` | matplotlib: barras comparativas y barras verticales |
| `rag/rag.py` | pipeline de politicas: corpus, embeddings, respuesta |
| `rag/entorno.py` | aisla los pesos en `tools/models` (HF_HOME, RAG_MODELOS) |
| `rag/eval_herramientas.py` | mide las tres decisiones por separado |
| `rag/casos_herramientas.jsonl` | 22 casos con herramienta y parametros correctos |
| `rag/corpus/*.md` | 4 documentos de politicas, 24 fragmentos |

## Contrato de una herramienta

Cada herramienta declara su descripcion (lo que lee Kev), sus parametros (lo que llena
el modelo), un ejemplo y la funcion que ejecuta el SQL.

```python
"precio": {
    "descripcion": "Cuanto cuesta un producto, precio de lista, descuento por mayoreo",
    "params": {
        "producto": {"tipo": "texto", "descripcion": "nombre o codigo", "opcional": False},
        "cantidad": {"tipo": "entero", "descripcion": "cuantas piezas", "opcional": True},
    },
    "ejemplo": '{"producto": "guante de carnaza", "cantidad": 200}',
    "funcion": precio,
}
```

De ahi salen tres cosas sin escribir nada mas: el prompt que usa el modelo para extraer
parametros, la validacion de tipos y opciones, y una opcion nueva en el enrutador de Kev.

El resultado tiene forma fija y se convierte en eventos para el cliente:

```json
{"tipo": "texto",   "texto": "Te llevas 200 pares de guante de carnaza a {bold: $73.95} cada par: {bold: $14,790} en total. De lista saldria en $87, asi que ahorras $2,610 (15%)."}
{"tipo": "tabla",   "columnas": ["desde cantidad", "precio unitario"], "filas": [[1, "$87"], [50, "$80"]]}
{"tipo": "grafica", "archivo": "rag/data/salida/precios-<ns>.png", "titulo": "Precio por volumen"}
{"tipo": "fuente",  "texto": "productos y tramos de mayoreo"}
```

Las marcas `{bold: ...}` las pinta la web en negritas; la terminal las quita con
`herramientas.texto_plano`. Las cifras de la grafica nunca salen del modelo: la
herramienta pasa listas y etiquetas y matplotlib solo dibuja.

## Lo que se le quito al modelo

| Decision | Antes | Ahora |
|---|---|---|
| Que area responde | el modelo de 6 GB | Kev, 0.8B, 250 ms |
| Escribir la consulta | texto-a-SQL libre | SQL fijo con parametros ligados |
| Calcular cifras | el modelo | SQLite y Python |
| Dias de vacaciones por antiguedad | el modelo | herramienta `vacaciones`, regla en Python |
| Elegir anios relativos | el modelo | si la pregunta no trae anio, los dos ultimos con datos |
| Dibujar | el modelo | matplotlib con especificacion |
| Validar | nadie | `validar()` y la propia herramienta |

Quedan dos responsabilidades reales: elegir la herramienta y llenar parametros. Las dos
se miden.

## Numeros medidos en este equipo (M1, 16 GB)

Enrutado y parametros, 22 casos (`rag/eval_herramientas.py`):

| Metrica | Resultado |
|---|---|
| herramienta correcta (Kev + reglas) | **22/22** |
| parametros correctos (9B 4-bit) | **18/18** |
| pregunta completa de punta a punta | **22/22** |
| las 22 preguntas de corrido | 79 s (antes 156 s) |

Tiempos del flujo con herramientas: Kev 160-500 ms, extraccion de parametros 3.6 s
(precio, 2 campos) a 6.0 s (comparativa, 5 campos); la primera pregunta despues de
cargar el modelo paga ~1.8 s extra de compilacion de kernels de Metal. SQL y grafica
menos de 100 ms. Total 4 a 7 s por pregunta en caliente.

El prompt de parametros se mide y se recorta: 93 a 140 tokens por herramienta, contra
157 a 285 de la primera version. Bajar el tamaño del prompt fue lo que recorto el tiempo,
no tocar el modelo.

Recuperacion de politicas, 18 preguntas, top 1 / top 3:

| Metodo | @1 | @3 |
|---|---|---|
| BM25 (lexico) | 50% | 61% |
| e5-small, coseno plano | 72% | 89% |
| e5-small centrado + empuje de area | **72%** | **94%** |

Generacion con Qwen3.5-9B 4-bit: primer token 5.3 s, 11 tok/s, pico 7.3 GB. Kev mas el
9B caben juntos en 16 GB sin swap.

## Limites conocidos

Lo que se pospuso a proposito (login, TLS, dominio y despliegue) vive en
la sección de acceso del proyecto.

- Aritmetica: el 9B a 4 bits no calcula bien sobre una regla. Con "llevo 4 anios"
  contesto 16, 14 y 20 dias; la regla da 18. Por eso las cifras de datos van por SQL
  y las vacaciones por antiguedad ya salen de la herramienta `vacaciones`. El resto
  de cuentas de politicas sigue dependiendo del modelo.
- Preguntas elipticas en politicas ("me corte la mano con una sierra") traen fragmentos
  medicos genericos, no el de accidentes de trabajo.
- Fuera de tema: Kev siempre elige una de cuatro herramientas. `comparativa` se frena
  con una senal de dominio (ventas, margen, mes, producto) y devuelve aclaracion; en
  `politica` el modelo dice que no esta en los fragmentos; `precio` y `existencia` no
  encuentran el producto. No hay una opcion "ninguna" en el enrutador: agregarla baja
  el acierto de Kev de 20/20 a 10/20.
- Graficas: cada respuesta escribe un PNG con marca de tiempo y se conservan los
  ultimos 80. Antes dos preguntas compartian archivo y el navegador podia mostrar uno
  viejo.
- Escrituras: no hay. Reagendar o cambiar una cita no existe todavia; cuando exista, la
  herramienta propone y el usuario confirma antes de aplicar.
- El corpus y la base son de prueba, escritos a mano. Con datos reales hay que rehacer el
  indice y revisar los nombres de productos.

## Agregar la herramienta 21

1. Escribe la funcion con su SQL parametrizado y que devuelva `_resultado(...)`.
2. Declara la entrada en `CATALOGO` con descripcion, params, ejemplo y funcion.
3. Agrega 3 casos a `rag/casos_herramientas.jsonl`.
4. Corre `python rag/eval_herramientas.py --solo-router`.

Si Kev confunde dos herramientas, la descripcion esta mal escrita: son las palabras que
usa para decidir. Si el modelo llena mal un parametro, el campo necesita mas contexto o
un valor por defecto en el esquema.

## Licencia

[MIT](LICENSE). Kev tiene su propia licencia.
