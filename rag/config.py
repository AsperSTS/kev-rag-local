"""Detecta el hardware y decide como correr el asistente en este equipo.

    python rag/config.py             # muestra el plan y lo guarda en rag/config.json
    python rag/config.py --reconfig  # vuelve a detectar aunque ya exista

La idea: un inicio en frio en cualquier maquina escribe un plan con lo que hay.
Nada de secretos ni de red: solo mira el equipo y los binarios instalados.

El plan tiene cuatro decisiones:

    chat        mlx (en proceso) u openai (Ollama, vLLM, llama.cpp, LM Studio)
    vision      mlx-vlm u openai; None si no hay con que describir imagenes
    embeddings  torch en mps, cuda o cpu
    ocr         vision (macOS), tesseract, rapidocr, vlm o None

Las variables de entorno mandan sobre lo detectado: LLM_BASE_URL, LLM_MODEL,
VLM_BASE_URL, VLM_MODEL, OCR_BACKEND, EMB_DEVICE, EMB_BACKEND.
"""

import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import entorno

HERE = Path(__file__).resolve().parent
ARCHIVO = HERE / "config.json"
OLLAMA = "http://127.0.0.1:11434"
VERSION = 1

CHAT_MAC_GRANDE = "mlx-community/Qwen3.5-9B-4bit"
CHAT_MAC_CHICO = "mlx-community/Qwen3.5-4B-MLX-4bit"
CHAT_OLLAMA_GRANDE = "qwen3.5:9b"
CHAT_OLLAMA_CHICO = "qwen3.5:4b"
VISION_MAC = "mlx-community/Qwen3-VL-4B-Instruct-4bit"
VISION_OLLAMA = "qwen3-vl:4b"
EMB_MODEL = "intfloat/multilingual-e5-small"


# ---------------------------------------------------------------------------
# Lo que hay en la maquina
# ---------------------------------------------------------------------------

def _ram_gb():
    try:
        if sys.platform == "darwin":
            bruto = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                   text=True, timeout=2).stdout.strip()
            return round(int(bruto) / 2**30)
        if sys.platform.startswith("linux"):
            for linea in Path("/proc/meminfo").read_text().splitlines():
                if linea.startswith("MemTotal:"):
                    return round(int(linea.split()[1]) / 1024**2)
        if sys.platform == "win32":
            import ctypes

            class Mem(ctypes.Structure):
                _fields_ = [("largo", ctypes.c_ulong), ("carga", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("disponible", ctypes.c_ulonglong),
                            ("virtual", ctypes.c_ulonglong), ("virtual_disp", ctypes.c_ulonglong),
                            ("extension", ctypes.c_ulonglong)]

            dato = Mem()
            dato.largo = ctypes.sizeof(Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(dato))
            return round(dato.total / 2**30)
    except Exception:
        pass
    return 0


def _cpu():
    if sys.platform == "darwin":
        try:
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                  capture_output=True, text=True, timeout=2).stdout.strip() or "Apple Silicon"
        except Exception:
            return "Apple Silicon"
    return platform.processor() or platform.machine()


def _gpu():
    """Devuelve (nombre, vram_gb, unificada). Solo NVIDIA y Apple; el resto es CPU."""
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "Apple Silicon (memoria unificada)", _ram_gb(), True
    try:
        salida = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3).stdout.strip()
        if salida:
            nombre, mib = [x.strip() for x in salida.splitlines()[0].split(",")]
            return nombre, round(int(float(mib)) / 1024), False
    except Exception:
        pass
    return None, 0, False


def _hay(modulo):
    return importlib.util.find_spec(modulo) is not None


def _ollama_vivo(timeout=0.5):
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _torch_device():
    try:
        import numpy  # noqa: F401  antes de torch: evita el choque de libomp en este entorno
        import torch
        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def detectar():
    """Mira el equipo y devuelve el plan. No escribe nada."""
    sistema, maquina = platform.system(), platform.machine()
    ram = _ram_gb()
    gpu, vram, unificada = _gpu()
    mac = sistema == "Darwin" and maquina == "arm64"
    mlx = _hay("mlx_lm")
    mlx_vlm = _hay("mlx_vlm")
    ollama_bin = shutil.which("ollama") is not None
    ollama_vivo = _ollama_vivo()
    tesseract = shutil.which("tesseract") is not None
    notas = []

    # -- chat -------------------------------------------------------------
    env_base = os.environ.get("LLM_BASE_URL")
    if env_base:
        motor, base = "openai", env_base
        modelo = os.environ.get("LLM_MODEL", CHAT_OLLAMA_CHICO)
    elif mac and mlx:
        motor, base = "mlx", None
        modelo = CHAT_MAC_GRANDE if ram >= 14 else CHAT_MAC_CHICO
    elif ollama_vivo or ollama_bin:
        motor, base = "openai", f"{OLLAMA}/v1"
        grande = (vram >= 10) or (unificada and ram >= 24)
        modelo = CHAT_OLLAMA_GRANDE if grande else CHAT_OLLAMA_CHICO
        if not ollama_vivo:
            notas.append(f"Ollama esta instalado pero no corriendo: ollama serve")
        notas.append(f"modelo de texto: ollama pull {modelo}")
    else:
        motor, base, modelo = "openai", f"{OLLAMA}/v1", CHAT_OLLAMA_CHICO
        notas.append("sin motor local: instala Ollama o define LLM_BASE_URL")

    # -- vision -----------------------------------------------------------
    if os.environ.get("VLM_BASE_URL"):
        vision = {"motor": "openai", "modelo": os.environ.get("VLM_MODEL", VISION_OLLAMA),
                  "base_url": os.environ["VLM_BASE_URL"]}
    elif mac and mlx_vlm:
        vision = {"motor": "mlx-vlm", "modelo": VISION_MAC, "base_url": None}
    elif ollama_vivo or ollama_bin:
        vision = {"motor": "openai", "modelo": VISION_OLLAMA, "base_url": f"{OLLAMA}/v1"}
        notas.append(f"imagenes: ollama pull {VISION_OLLAMA}")
    else:
        vision = {"motor": None, "modelo": None, "base_url": None}

    # -- OCR --------------------------------------------------------------
    if os.environ.get("OCR_BACKEND"):
        ocr = os.environ["OCR_BACKEND"]
    elif _hay("ocrmac"):
        ocr = "vision"
    elif tesseract:
        ocr = "tesseract"
    elif _hay("rapidocr"):
        ocr = "rapidocr"
    elif vision["motor"]:
        ocr = "vlm"
    else:
        ocr = None
        notas.append("sin OCR: instala ocrmac en Mac o tesseract en el resto")

    if mac and not mlx_vlm:
        notas.append("para imagenes en Mac: pip install mlx-vlm")
    if mac and not _hay("ocrmac"):
        notas.append("para OCR en Mac: pip install ocrmac")

    return {
        "version": VERSION,
        "creado": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "hardware": {
            "sistema": sistema, "maquina": maquina, "cpu": _cpu(),
            "ram_gb": ram, "gpu": gpu, "vram_gb": vram, "unificada": unificada,
        },
        "chat": {"motor": motor, "modelo": modelo, "base_url": base},
        "vision": vision,
        "embeddings": {
            "backend": os.environ.get("EMB_BACKEND", "torch"),
            "device": os.environ.get("EMB_DEVICE") or _torch_device(),
            "modelo": EMB_MODEL,
        },
        "ocr": {"backend": ocr, "idioma": "spa"},
        "notas": notas,
    }


# ---------------------------------------------------------------------------
# Guardar, cargar, resumir
# ---------------------------------------------------------------------------

def _huella(plan):
    h = plan["hardware"]
    return f"{h['sistema']}|{h['maquina']}|{h['ram_gb']}|{h['gpu']}"


def guardar(plan):
    ARCHIVO.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan


def _env_encima(plan):
    """Variables de entorno mandan sobre el archivo, sin reescribirlo."""
    if os.environ.get("LLM_BASE_URL"):
        plan["chat"].update(motor="openai", base_url=os.environ["LLM_BASE_URL"],
                            modelo=os.environ.get("LLM_MODEL", plan["chat"]["modelo"]))
    if os.environ.get("LLM_MODEL") and plan["chat"]["motor"] != "openai":
        plan["chat"]["modelo"] = os.environ["LLM_MODEL"]
    if os.environ.get("VLM_BASE_URL"):
        plan["vision"].update(motor="openai", base_url=os.environ["VLM_BASE_URL"],
                              modelo=os.environ.get("VLM_MODEL", VISION_OLLAMA))
    if os.environ.get("OCR_BACKEND"):
        plan["ocr"]["backend"] = os.environ["OCR_BACKEND"]
    if os.environ.get("EMB_DEVICE"):
        plan["embeddings"]["device"] = os.environ["EMB_DEVICE"]
    return plan


_PLAN = None


def cargar(forzar=False):
    """Devuelve el plan. Lo detecta si falta, si cambio el equipo o si forzar.

    Se guarda en memoria: detectar importa torch y consulta la GPU, y no vale la
    pena repetirlo en cada pregunta. El archivo es del equipo; si se copia a otra
    maquina, la huella no coincide y se vuelve a detectar solo.
    """
    global _PLAN
    if _PLAN is not None and not forzar:
        return _PLAN

    if ARCHIVO.exists() and not forzar:
        try:
            plan = json.loads(ARCHIVO.read_text(encoding="utf-8"))
            actual = detectar()
            if plan.get("version") == VERSION and _huella(plan) == _huella(actual):
                _PLAN = _env_encima(plan)
                return _PLAN
        except Exception:
            pass

    _PLAN = guardar(detectar())
    return _PLAN


def resumen(plan):
    h, c, v, e, o = (plan["hardware"], plan["chat"], plan["vision"],
                     plan["embeddings"], plan["ocr"])
    lineas = [
        f"equipo     {h['sistema']} {h['maquina']}, {h['ram_gb']} GB, {h['cpu']}",
        f"gpu        {h['gpu'] or 'ninguna'}"
        + (f", {h['vram_gb']} GB" if h["gpu"] else ""),
        f"modelos    {entorno.HUB}",
        f"chat       {c['motor']}  {c['modelo']}" + (f"  {c['base_url']}" if c["base_url"] else ""),
        f"vision     {v['motor'] or 'apagada'}  {v['modelo'] or ''}".rstrip(),
        f"embeddings {e['backend']} en {e['device']}  {e['modelo']}",
        f"ocr        {o['backend'] or 'ninguno'}",
    ]
    if plan.get("notas"):
        lineas += ["", "notas:"] + [f"  - {n}" for n in plan["notas"]]
    return "\n".join(lineas)


def main():
    forzar = "--reconfig" in sys.argv or "--forzar" in sys.argv
    plan = cargar(forzar=forzar)
    print(resumen(plan))
    print(f"\nplan en {ARCHIVO}")


if __name__ == "__main__":
    main()
