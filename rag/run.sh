#!/bin/sh
# Atajo: ./rag/run.sh "pregunta"  ->  usa el python del entorno conda kev
cd "$(dirname "$0")/.." || exit 1
if [ -n "$RAG_PYTHON" ]; then PY=$RAG_PYTHON
elif [ -x "$HOME/miniforge3/envs/kev/bin/python" ]; then PY=$HOME/miniforge3/envs/kev/bin/python
else PY=$(command -v python3) || { echo "define RAG_PYTHON"; exit 1; }
fi
exec "$PY" rag/rag.py "$@"
