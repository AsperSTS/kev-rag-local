"""RAG local: Kev-0.8B elige el area, los embeddings traen los fragmentos, Qwen3.5 responde.

Uso:
    python rag/rag.py "cuantos dias de vacaciones si llevo 4 anios"
    python rag/rag.py --no-llm "..."              # solo enrutado + recuperacion
    python rag/rag.py --area rh "..."             # fuerza el area
    python rag/rag.py --lote rag/preguntas.txt --json out.json

El corpus son 4 documentos de politicas en rag/corpus/. Cada encabezado "## " es un
fragmento, y ese fragmento es la unidad que se recupera y se cita.

Recuperacion con embeddings (multilingual-e5-small) y no con BM25 porque se midio:
BM25 acierta 50% en el primer lugar, los embeddings 72% y 94% en el top 3. BM25
falla donde el usuario no usa las palabras del documento ("me corte la mano"
contra "accidente de trabajo").

Los vectores se centran en la media del corpus. No cambia el acierto, pero separa
los puntajes: sin centrar todo da 0.79-0.85 y no se distingue una pregunta del
dominio de una que no tiene nada que ver.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kev"))  # el clone de kev: paquete `kev` y quien.py
sys.path.insert(0, str(HERE))
import entorno  # noqa: F401,E402  fija HF_HOME antes de cualquier import de HF
from quien import load_model as load_kev  # noqa: E402

# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------

# Area tal como la ve Kev, con la descripcion que usa para decidir.
AREAS = {
    "contabilidad": "Facturas, CFDI, pagos a proveedores, reembolsos, impuestos, cierre contable, presupuesto de gastos",
    "rh": "Personal, vacaciones, permisos, contratacion, nomina, aguinaldo, desempeno, trabajo remoto",
    "servicio medico": "Salud de los trabajadores, consulta, incapacidad, accidentes, examenes, salud mental",
    "direccion": "Decisiones de negocio, estrategia, comite, conflictos entre areas, inversiones, adquisiciones",
}

# Area -> archivo dentro de rag/corpus/. "servicio medico" se guarda como medico.md.
FILES = {"contabilidad": "contabilidad.md", "rh": "rh.md",
         "servicio medico": "medico.md", "direccion": "direccion.md"}

CORPUS = HERE / "corpus"
EMB_MODEL = "intfloat/multilingual-e5-small"  # 118 MB, 384 dimensiones
AREA_BOOST = 0.06  # empuje a los fragmentos del area que eligio Kev (coseno extra)
KEV = "jaredpalmer/kev-0.8b"
LLM = "mlx-community/Qwen3.5-9B-4bit"  # 6 GB, entra junto a Kev en 16 GB


# ---------------------------------------------------------------------------
# Corpus: leer los markdown y partirlos por encabezado "## "
# ---------------------------------------------------------------------------

def load_corpus():
    """Devuelve la lista de fragmentos: {area, title, text}."""
    chunks = []
    for area, name in FILES.items():
        text = (CORPUS / name).read_text(encoding="utf-8")
        # [1:] tira lo que va antes del primer "## " (el titulo del documento).
        for block in re.split(r"^## ", text, flags=re.M)[1:]:
            title, _, body = block.partition("\n")
            body = body.strip()
            if body:
                chunks.append({"area": area, "title": title.strip(), "text": body})
    return chunks


# ---------------------------------------------------------------------------
# Recuperacion: embeddings de e5, centrados y normalizados
# ---------------------------------------------------------------------------

class Retriever:
    """Busca fragmentos por similitud semantica.

    Un fragmento se representa con un vector unitario (norma 1). La similitud es
    el producto punto, que con vectores unitarios es el coseno.
    """

    def __init__(self, chunks, model_name=EMB_MODEL):
        import torch  # import local: tarda ~1 s y no hace falta para --ayuda
        from transformers import AutoModel, AutoTokenizer

        quiet_libs()

        self.torch = torch
        self.chunks = chunks
        self.name = model_name
        self.device = (os.environ.get("EMB_DEVICE")
                       or ("mps" if torch.backends.mps.is_available()
                           else "cuda" if torch.cuda.is_available() else "cpu"))
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModel.from_pretrained(model_name).to(self.device).eval()
        self.mean, self.vectors = self._index()

    # -- construccion del indice -------------------------------------------

    def _passage(self, c):
        """Texto que se vectoriza: el titulo da contexto al fragmento."""
        return f"{c['title']}. {c['text']}"

    def _index(self):
        """Carga el indice del cache o lo calcula. Devuelve (media, vectores)."""
        # El cache se invalida solo si cambia el texto del corpus o el modelo.
        key = hashlib.sha256(
            (self.name + "|" + "|".join(c["area"] + c["title"] + c["text"] for c in self.chunks)).encode()
        ).hexdigest()[:16]
        cache = CORPUS / f"emb-{self.name.split('/')[-1]}-{key}.npz"

        if cache.exists():
            data = np.load(cache)
            if len(data["v"]) == len(self.chunks):  # mismo corpus y modelo
                return data["mean"], data["v"]

        t = time.time()
        raw = self._embed([self._passage(c) for c in self.chunks], "passage")
        mean = raw.mean(axis=0)
        vectors = self._unit(raw - mean)  # centrar separa los vectores de e5
        np.savez(cache, mean=mean, v=vectors)
        print(f"  indice nuevo en {time.time() - t:.1f} s ({cache.name})")
        return mean, vectors

    # -- vectores ----------------------------------------------------------

    def _embed(self, texts, kind, batch=16):
        """Vectoriza textos. e5 espera el prefijo 'query:' o 'passage:'."""
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tok([f"{kind}: {t}" for t in texts[i:i + batch]],
                           padding=True, truncation=True, max_length=512, return_tensors="pt")
            enc = enc.to(self.device)
            with self.torch.no_grad():
                hidden = self.model(**enc).last_hidden_state
            # Promedio de tokens con atencion (mean pooling), ignorando el relleno.
            mask = enc["attention_mask"].unsqueeze(-1).float()
            out.append(((hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-6)).cpu().numpy())
        return np.vstack(out).astype(np.float32)

    @staticmethod
    def _unit(x):
        return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)

    # -- consulta ----------------------------------------------------------

    def search(self, query, k=3, area=None, boost=AREA_BOOST):
        """Devuelve los k fragmentos mas parecidos: [(puntaje, fragmento)].

        No filtra por area: busca en todo el corpus y suma `boost` a los fragmentos
        del area que eligio Kev. Filtrar en duro pierde la respuesta cuando Kev se
        equivoca (una compra de 80 mil puede ser direccion o contabilidad); empujar
        solo desempata.
        """
        q = self._unit(self._embed([query], "query")[0] - self.mean)
        scores = self.vectors @ q  # coseno contra todo el corpus
        if area:
            scores = scores + np.array([boost if c["area"] == area else 0.0
                                        for c in self.chunks], dtype=np.float32)
        order = np.argsort(-scores)[:k]
        return [(float(scores[i]), self.chunks[i]) for i in order]


# ---------------------------------------------------------------------------
# Enrutado con Kev
# ---------------------------------------------------------------------------

def route(server, question):
    """Pregunta a Kev que area debe responder. Devuelve (area, probabilidades, ms)."""
    from kev.api import SystemOneRequest

    t = time.time()
    body = server.answer(SystemOneRequest(model="kev-latest", state=question, questions={
        "area": {"type": "choice",
                 "instructions": "Que area debe responder esta pregunta?",
                 "criteria": AREAS}}))
    answer = body["answers"]["area"]
    return answer["choice"], answer["probabilities"], (time.time() - t) * 1000


# ---------------------------------------------------------------------------
# Generacion con mlx-lm
# ---------------------------------------------------------------------------

SYSTEM = (
    "Eres el asistente interno de una empresa mexicana. Respondes solo con la informacion "
    "de los fragmentos de politicas que recibes. Si la respuesta no esta en los fragmentos, "
    "lo dices y sugieres con que area preguntar. Citas el numero del fragmento usado entre "
    "corchetes. Respondes en espanol, en 4 lineas o menos, con las cifras exactas de los "
    "documentos."
)


def build_prompt(tok, question, chunks):
    """Arma el prompt de chat con los fragmentos numerados [1], [2], [3]."""
    context = "\n\n".join(
        f"[{i}] ({c['area']}) {c['title']}\n{c['text']}" for i, c in enumerate(chunks, 1)
    )
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Fragmentos:\n{context}\n\nPregunta: {question}"},
    ]
    try:
        # Desactivar el razonamiento previo: respuestas cortas y rapidas.
        return tok.apply_chat_template(messages, add_generation_prompt=True,
                                       tokenize=False, enable_thinking=False)
    except TypeError:  # plantillas que no aceptan el parametro
        return tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)


def load_llm(name):
    """Carga el modelo de respuesta. Devuelve (modelo, tokenizador, segundos)."""
    from mlx_lm import load

    quiet_libs()
    t = time.time()
    model, tok = load(name)
    return model, tok, time.time() - t


def generate(model, tok, prompt, max_tokens=320, status=None, imprimir=True):
    """Genera token por token. Devuelve el texto y las metricas.

    imprimir=False se usa para pedir JSON de parametros sin llenar la pantalla.
    """
    from mlx_lm import stream_generate

    t0 = time.time()
    ttft = None
    parts = []
    last = None
    for response in stream_generate(model, tok, prompt=prompt, max_tokens=max_tokens):
        if ttft is None:
            ttft = time.time() - t0
            if status:  # el primer token reemplaza la linea de carga
                status.stop()
        parts.append(response.text)
        last = response
        if imprimir:
            print(response.text, end="", flush=True)
    if imprimir:
        print()

    total = time.time() - t0
    text = "".join(parts).strip()
    decode_s = max(total - (ttft or 0), 1e-6)
    return {
        "text": text,
        "ttft_s": round(ttft or 0, 2),
        "total_s": round(total, 2),
        "tokens": len(parts),
        "tok_s": round(len(parts) / decode_s, 1),
        # mlx-lm ya mide esto; se usa cuando el campo existe.
        "prompt_tokens": getattr(last, "prompt_tokens", None),
        "prompt_tok_s": round(getattr(last, "prompt_tps", 0) or 0, 1),
        "peak_mem_gb": round(getattr(last, "peak_memory", 0) or 0, 2),
    }


# ---------------------------------------------------------------------------
# Flujo completo de una pregunta
# ---------------------------------------------------------------------------

def silence():
    """Apaga barras de descarga, telemetria y avisos de las librerias.

    Se llama antes de importar transformers/mlx, que leen estas variables al cargar.
    """
    for k, v in (("HF_HUB_DISABLE_PROGRESS_BARS", "1"),
                 ("HF_HUB_DISABLE_TELEMETRY", "1"),
                 ("TRANSFORMERS_VERBOSITY", "error"),
                 ("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1"),
                 ("TOKENIZERS_PARALLELISM", "false")):
        os.environ.setdefault(k, v)
    warnings.filterwarnings("ignore")


def quiet_libs():
    """Silencia las barras que ya estan importadas (pesos de transformers, hub)."""
    for mod, fn in (("transformers.utils.logging", "disable_progress_bar"),
                    ("huggingface_hub.utils", "disable_progress_bars")):
        try:
            getattr(__import__(mod, fromlist=[fn]), fn)()
        except Exception:
            pass


class Status:
    """Linea de carga animada mientras se trabaja; se borra al terminar.

    Solo escribe si la salida es una terminal, asi que al redirigir a un archivo
    no quedan caracteres de control ni restos de la animacion.
    """

    FRAMES = "\u280b\u2819\u2839\u2838\u283c\u2834\u2826\u2827\u2807\u280f"

    def __init__(self, enabled=True):
        self.enabled = bool(enabled) and sys.stdout.isatty()
        self.text = ""
        self._stop = threading.Event()
        self._thread = None

    def __enter__(self):
        if self.enabled:
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *_exc):
        self.stop()

    def update(self, text):
        self.text = text

    def stop(self):
        """Detiene la animacion y borra la linea (idempotente)."""
        if self._thread and self._thread.is_alive():
            self._stop.set()
            self._thread.join()
        self.clear()

    def clear(self):
        if self.enabled:
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()

    def _spin(self):
        i, t0 = 0, time.time()
        while not self._stop.wait(0.08):
            frame = self.FRAMES[i % len(self.FRAMES)]
            i += 1
            sys.stdout.write(f"\r\033[K  {frame} {self.text} {time.time() - t0:.0f}s")
            sys.stdout.flush()


def bar(p, width=16):
    """Barra de bloques para una probabilidad o relevancia entre 0 y 1."""
    p = max(0.0, min(1.0, p))
    filled = round(p * width)
    return "\u2588" * filled + "\u2591" * (width - filled)


# ---------------------------------------------------------------------------
# Presentacion: color solo en terminal, texto plano si se redirige
# ---------------------------------------------------------------------------

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _sgr(code):
    return f"\033[{code}m" if COLOR else ""


BOLD, DIM, RESET = _sgr(1), _sgr(2), _sgr(0)
GREEN, YELLOW, RED, CYAN = _sgr(32), _sgr(33), _sgr(31), _sgr(36)


def show_routing(area, probs, ms):
    """Area elegida y el reparto de probabilidades, con la ganadora marcada."""
    print(f"\n{BOLD}Area{RESET} {DIM}elegida por Kev en {ms:.0f} ms{RESET}")
    w = max(len(n) for n in probs)
    for name, p in sorted(probs.items(), key=lambda kv: -kv[1]):
        mark = f"  {GREEN}<= elegida{RESET}" if name == area else ""
        print(f"  {name:<{w}}  {bar(p)} {p:5.1%}{mark}")


def show_hits(hits, ms):
    """Fragmentos ordenados; la barra es relativa al mejor puntaje."""
    print(f"\n{BOLD}Fragmentos{RESET} {DIM}recuperados en {ms:.0f} ms{RESET}")
    if not hits:
        print(f"  {RED}ninguno{RESET}")
        return
    top = max(s for s, _ in hits) or 1.0
    for i, (s, ch) in enumerate(hits, 1):
        print(f"  {i}. {bar(s / top, 12)} {s:4.2f}  {ch['area']:<15} {ch['title']}")


def show_sources(text, hits, compact=False):
    """Traduce los [n] de la respuesta a documento y titulo."""
    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text)
                    if 1 <= int(n) <= len(hits)})
    if not cited:
        return
    if compact and len(cited) == 1:
        ch = hits[cited[0] - 1][1]
        print(f"\n{DIM}Fuente: {ch['area']} - {ch['title']}{RESET}")
        return
    print(f"\n{DIM}Fuentes{RESET}")
    for n in cited:
        ch = hits[n - 1][1]
        print(f"  {DIM}[{n}] {ch['area']} - {ch['title']}{RESET}")


def show_stats(stats):
    print(f"\n{DIM}{stats['tokens']} tokens, primer token {stats['ttft_s']} s, "
          f"{stats['tok_s']} tok/s, total {stats['total_s']} s{RESET}")


def ask(question, server, retriever, args, llm=None):
    """Enruta, recupera y responde. Devuelve un dict con todo lo medido."""
    verbose = args.verbose
    if verbose:
        print(f"{DIM}{question}{RESET}")

    with Status(enabled=not verbose) as st:
        st.update("buscando el area")
        area, probs, route_ms = route(server, question)
        if verbose:
            show_routing(area, probs, route_ms)

        search_area = args.area or area  # --area manda sobre Kev
        st.update("buscando en las politicas")
        t = time.time()
        hits = retriever.search(question, k=args.chunks, area=search_area)
        embed_ms = (time.time() - t) * 1000
        if verbose:
            show_hits(hits, embed_ms)

        out = {
            "pregunta": question,
            "area": area,
            "area_busqueda": search_area,
            "probabilidades": {k: round(v, 3) for k, v in probs.items()},
            "ms_enrutado": round(route_ms),
            "ms_recuperacion": round(embed_ms),
            "fragmentos": [{"score": round(s, 3), "area": c["area"], "titulo": c["title"]}
                           for s, c in hits],
            "respuesta": None,
        }

        if args.no_llm:
            print(f"\n{BOLD}Fragmentos completos{RESET}")
            for i, (_, c) in enumerate(hits, 1):
                print(f"\n{CYAN}[{i}] ({c['area']}) {c['title']}{RESET}\n{c['text']}")
            return out

        model, tok = llm
        if not hits:
            print(f"\n{RED}sin fragmentos: no hay con que responder{RESET}")
            return out

        st.update("redactando")
        if verbose:
            print(f"\n{BOLD}Respuesta{RESET}\n")
        else:
            print()
        stats = generate(model, tok, build_prompt(tok, question, [c for _, c in hits]),
                         status=st)

    out["respuesta"] = stats.pop("text")
    show_sources(out["respuesta"], hits, compact=not verbose)
    if verbose:
        show_stats(stats)
    out.update(stats)
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def read_questions(path):
    """Una pregunta por linea; ignora vacias y comentarios con #."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def main():
    ap = argparse.ArgumentParser(description="RAG local con enrutado de Kev.")
    ap.add_argument("pregunta", nargs="*", help="la pregunta, entre comillas")
    ap.add_argument("--area", choices=list(AREAS), help="fuerza el area (ignora lo que diga Kev)")
    ap.add_argument("--chunks", type=int, default=3, help="fragmentos que recibe el modelo")
    ap.add_argument("--no-llm", action="store_true", help="solo enrutado y recuperacion")
    ap.add_argument("--lote", metavar="ARCHIVO", help="una pregunta por linea; carga todo una sola vez")
    ap.add_argument("--json", metavar="ARCHIVO", help="guarda los resultados en JSON")
    ap.add_argument("--emb", default=EMB_MODEL, help="modelo de embeddings")
    ap.add_argument("--llm", default=LLM, help="modelo que responde")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="muestra enrutado, fragmentos recuperados y tiempos")
    args = ap.parse_args()

    args.verbose = args.verbose or args.no_llm
    silence()

    questions = read_questions(args.lote) if args.lote else [" ".join(args.pregunta)]
    if not questions[0]:
        ap.error("falta la pregunta o --lote ARCHIVO")

    chunks = load_corpus()
    load_s = 0.0
    with Status(enabled=not args.verbose) as st:
        st.update("preparando el corpus")
        retriever = Retriever(chunks, args.emb)
        if args.verbose:
            print(f"{DIM}corpus: {len(chunks)} fragmentos en {len(AREAS)} areas{RESET}")

        st.update("cargando el enrutador")
        t = time.time()
        server, _ = load_kev(KEV)
        if args.verbose:
            print(f"{DIM}Kev cargado en {time.time() - t:.1f} s{RESET}")

        llm = None
        if not args.no_llm:
            st.update(f"cargando {args.llm.split('/')[-1]}")
            t = time.time()
            model, tok, load_s = load_llm(args.llm)
            llm = (model, tok)
            if args.verbose:
                print(f"{DIM}{args.llm.split('/')[-1]} cargado en {load_s:.1f} s{RESET}")

    results = []
    for i, question in enumerate(questions, 1):
        if len(questions) > 1:
            print(f"\n=== [{i}/{len(questions)}] {question}")
        results.append(ask(question, server, retriever, args, llm=llm))

    if args.json:
        payload = {"llm": args.llm, "embeddings": args.emb, "carga_llm_s": round(load_s, 1),
                   "resultados": results}
        Path(args.json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nresultados en {args.json}")


if __name__ == "__main__":
    main()
