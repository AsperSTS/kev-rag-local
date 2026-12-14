# Backend y UI

Dos comandos, sin instalar nada nuevo en la Mac:

```bash
./rag/servidor.sh              # UI en http://127.0.0.1:8765
./rag/servidor.sh --abrir      # y abre el navegador
./rag/servidor.sh --sin-llm    # sin el 9B: solo recuperacion, arranca en 6 s
```

El primer arranque mira el equipo y escribe `rag/config.json`: sistema, RAM, GPU,
si hay mlx, mlx-vlm, Ollama, Tesseract u ocrmac. De ahi elige motor de texto,
vision, embeddings y OCR. En otra maquina el archivo no coincide y se vuelve a
detectar solo. `--reconfig` fuerza la deteccion.

Para ver el plan sin levantar el servidor:

```bash
python rag/config.py
python rag/backends.py     # prueba embeddings y OCR
```

## Que hay

La UI escucha en `http://127.0.0.1:8765`. Desde otro equipo de la red:
`./rag/servidor.sh --host 0.0.0.0` y abre `http://IP-DE-LA-MAC:8765`. Sin login:
solo red de confianza, ver `PENDIENTES.md`.

El boton `?` del encabezado abre la ayuda: preguntas de ejemplo por area y la lista
de lo que el asistente puede hacer. Tocar una pregunta la envia tal cual. Si el indice
visual no carga, el boton de foto se apaga y la ayuda lo dice.

| Archivo | Que hace |
|---|---|
| `rag/config.py` | detecta hardware y escribe el plan de ejecucion |
| `rag/backends.py` | un solo `chat()`, `caption()`, `ocr()`, `embed()` para MLX y OpenAI |
| `rag/server.py` | FastAPI: estado, preguntar, archivos, y sirve la pagina |
| `rag/web/` | HTML, CSS y JS sin build ni dependencias |

El backend no importa mlx ni torch al cargar. Cada motor se importa la primera vez
que se usa. El modelo de texto se carga en segundo plano y `/api/estado` dice en
que paso va; la pagina lo muestra mientras arranca.

## Otro hardware

El contrato es OpenAI `/v1/chat/completions`. Con Ollama en Linux o Windows:

```bash
ollama pull qwen3.5:4b
ollama serve
export LLM_BASE_URL=http://127.0.0.1:11434/v1
export LLM_MODEL=qwen3.5:4b
python rag/server.py
```

Para vision, `ollama pull qwen3-vl:4b` y `VLM_BASE_URL` igual. Para OCR, Tesseract
con `spa` o `pip install rapidocr`. Los embeddings son e5 en torch; el device sale
de `EMB_DEVICE` o de lo detectado (`mps`, `cuda`, `cpu`).

## Modelos

Los pesos viven en `tools/models/hf/hub`: e5-small, Kev 0.8B, su base Qwen3.5-0.8B,
Qwen3.5-9B y Qwen3.5-4B. `rag/entorno.py` fija `HF_HOME` ahi antes de que
huggingface_hub se importe, asi que no se lee nada de `~/.cache/huggingface`.

```bash
python rag/config.py                    # imprime la ruta de modelos
RAG_MODELOS=/otra/ruta ./rag/server.py  # cambia la raiz
HF_HUB_OFFLINE=1 ./rag/server.py        # prohibe la red
python -m unittest discover -s rag/tests -v
```

Un modelo nuevo se descarga dentro del proyecto:

```bash
HF_HOME=tools/models/hf hf download <repo>
```

Despues se agrega a `rag/config.py` o `rag/rag.py` con su id. La carpeta tiene un
`.gitignore` para que los pesos nunca entren a git.

## API

```bash
curl localhost:8765/api/estado
curl -X POST localhost:8765/api/preguntar \
  -H 'Content-Type: application/json' \
  -d '{"pregunta":"cuanto cable calibre 12 hay en el norte?"}'

# el mismo trabajo, contando los pasos con Server-Sent Events
curl -N -X POST localhost:8765/api/preguntar/flujo \
  -H 'Content-Type: application/json' \
  -d '{"pregunta":"cuanto cable calibre 12 hay en el norte?"}'
```

La respuesta trae `eventos` (texto, tabla, grafica, imagen, fuente) y `meta`
(herramienta, parametros, probabilidades de Kev, milisegundos). La pagina solo
pinta esos eventos. El endpoint `/flujo` manda primero `{"tipo":"paso"}` y al final
`{"tipo":"fin"}` con los mismos eventos y la misma meta.

## Notas

- Escucha en `127.0.0.1` por defecto. `--host 0.0.0.0` lo abre a la red, sin
  autenticacion; solo en una red de confianza.
- La UI mantiene una sesion: "y en el sur?" o "y 500?" heredan el turno anterior.
  "Nueva" borra la sesion. La API directa debe mandar `sesion` en el cuerpo.
- Un proceso, una pregunta a la vez. El lock evita dos generaciones en 16 GB.
- `--sin-llm` fuerza la rama de politicas y responde con los titulos recuperados.
- Si el puerto esta ocupado: `--puerto 9000`.
- Fuera de tema: `comparativa` pide una senal de dominio y devuelve aclaracion; las
  otras ramas fallan seguras (sin producto o sin fragmento). No hay opcion "ninguna".
- Cada grafica es un PNG nuevo; se conservan los ultimos 80 en `rag/data/salida`.
