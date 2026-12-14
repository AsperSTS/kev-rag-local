"""Aisla los pesos del proyecto en tools/models y se lo dice a Hugging Face.

    import entorno
    entorno.MODELOS   # <repo>/tools/models
    entorno.HUB       # .../tools/models/hf/hub

HF_HOME y HF_HUB_CACHE se fijan antes de que huggingface_hub se importe, asi que
transformers, mlx-lm y el cargador de Kev resuelven los mismos ids de siempre
("intfloat/multilingual-e5-small", "jaredpalmer/kev-0.8b", "mlx-community/...")
contra la copia local del proyecto, no contra ~/.cache.

RAG_MODELOS mueve la raiz. Un modelo que falte se descarga dentro de tools/models,
nunca fuera. Para trabajar sin red: HF_HUB_OFFLINE=1.
"""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MODELOS = Path(os.environ.get("RAG_MODELOS", RAIZ / "tools" / "models")).expanduser().resolve()
HF = MODELOS / "hf"
HUB = HF / "hub"
HUB.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("HF_HOME", str(HF))
os.environ.setdefault("HF_HUB_CACHE", str(HUB))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def ruta(nombre):
    """Ruta local del modelo si ya esta; si no, el id tal cual (HF lo baja aqui)."""
    local = MODELOS / nombre
    return str(local) if local.exists() else nombre
