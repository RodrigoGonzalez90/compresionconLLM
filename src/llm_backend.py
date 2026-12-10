"""
Abstracción del backend LM para obtener distribuciones de probabilidad.

OllamaBackend: llama la API /v1/completions de Ollama (logprobs no siempre disponibles)
LlamaCppBackend: usa llama-cpp-python directamente, con soporte nativo de logprobs
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import List, Tuple

import httpx

log = logging.getLogger(__name__)

TOP_K = 64


def _leer_top_k_arit() -> int:
    try:
        return max(1, int(os.getenv("LM_TOP_K_ARIT", "256")))
    except ValueError:
        return 256


# Tamaño de la tabla del codificador aritmético: los K tokens más probables más un escape. Es distinto
# de TOP_K, que sigue rigiendo el esquema por rank y los backends sin IDs. Medido en investigacion/
# (resultados/topk_*): K=256 baja ~7 % los bytes frente a K=64 con el mismo tiempo de procesamiento;
# K mayor suma poca compresión y mucha sensibilidad numérica entre nodos. Los dos nodos de un par deben
# usar el mismo valor: la huella `fpa` del handshake depende de las tablas, así que un K distinto
# deshabilita el aritmético en ese par.
TOP_K_ARIT = _leer_top_k_arit()

# Tokens por bloque de contexto. Debe ser < n_ctx (512) y es parte del formato:
# encoder y decoder deben usar el mismo valor.
BLOCK_TOKENS = 448

# Vocabulario podado (src/vocab_prune.py). Por defecto se usa la lista 'es29k' (29.668 tokens más
# usados en español, elegidos con una muestra de Wikipedia + frases conversacionales; ver
# investigacion/). VOCAB_PODA=none usa el vocabulario completo. Los nodos de un mismo par deben
# usar la misma configuración: model_id del handshake incluye la huella de la lista.
PODA_POR_DEFECTO = "es29k"
PODA_APAGADA = ("", "none", "off", "0", "false", "no")
VOCAB_DIR = Path(__file__).resolve().parent.parent / "vocab"
VOCAB_FAMILIA = {"qwen2.5:0.5b": "qwen2.5", "qwen2.5:1.5b": "qwen2.5"}  # modelos con ese vocab
CACHE_HF = "/app/.cache/huggingface"
PODADO_DIR = "/app/.cache/podado"

# Mapeo nombre-ollama → (repo HuggingFace, filename GGUF)
GGUF_MODELS: dict[str, tuple[str, str]] = {
    "qwen2.5:1.5b":  ("Qwen/Qwen2.5-1.5B-Instruct-GGUF",       "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
    "qwen2.5:0.5b":  ("Qwen/Qwen2.5-0.5B-Instruct-GGUF",       "qwen2.5-0.5b-instruct-q4_k_m.gguf"),
    "phi3:mini":     ("microsoft/Phi-3-mini-4k-instruct-gguf",   "Phi-3-mini-4k-instruct-q4.gguf"),
    "llama3.2:1b":   ("bartowski/Llama-3.2-1B-Instruct-GGUF",    "Llama-3.2-1B-Instruct-Q4_K_M.gguf"),
    "tinyllama:1b":  ("TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF",  "tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf"),
}


def normalize_token(tok: str) -> str:
    """Convierte marcadores de espacio sentencepiece/GPT-2 a espacio real."""
    return tok.replace("▁", " ").replace("Ġ", " ")


class LLMBackend:
    """Interfaz base: dado un contexto, retorna los TOP_K tokens más probables."""

    def top_tokens(self, context: str) -> List[Tuple[str, float]]:
        """
        Retorna lista de (token_str_raw, logprob) ordenada por probabilidad desc.
        token_str_raw puede tener prefijos sentencepiece (▁, Ġ).
        """
        raise NotImplementedError

    def reset(self) -> None:
        """Resetea el estado interno (KV cache) antes de un nuevo mensaje."""
        pass

    def next_token(self, text: str) -> str:
        """
        Retorna el primer token del texto según el vocabulario propio del modelo.
        Garantiza que los boundaries OOV sean consistentes con el LM.
        Fallback: primer carácter.
        """
        return text[0] if text else ""

    def tokenize_with_ids(self, text: str) -> List[Tuple[str, int]]:
        """
        Tokeniza el texto y retorna pares (token_str_normalizado, vocab_id).
        Retorna lista vacía si el backend no soporta IDs (Ollama).
        """
        return []

    def id_to_token(self, token_id: int) -> str:
        """Convierte un vocab ID al string del token (normalizado). Fallback: ''."""
        return ""

    @property
    def vocab_size(self) -> int:
        """Tamaño del vocabulario. 0 si el backend no lo expone (Ollama)."""
        return 0


class OllamaBackend(LLMBackend):
    """Backend Ollama vía /v1/completions. logprobs no disponibles en todos los modelos."""

    def __init__(self, host: str, modelo: str):
        self.host = host.rstrip("/")
        self.modelo = modelo

    def top_tokens(self, context: str) -> List[Tuple[str, float]]:
        try:
            resp = httpx.post(
                f"{self.host}/v1/completions",
                json={
                    "model":       self.modelo,
                    "prompt":      context,
                    "max_tokens":  1,
                    "temperature": 0,
                    "logprobs":    TOP_K,
                    "stream":      False,
                },
                timeout=60.0,
            )
            resp.raise_for_status()
            data = resp.json()
            logprobs_obj = data["choices"][0].get("logprobs")
            if not logprobs_obj:
                log.debug("Ollama logprobs=null para %s", self.modelo)
                return []
            raw = (logprobs_obj.get("top_logprobs") or [{}])[0]
            if isinstance(raw, dict):
                items = list(raw.items())
            elif isinstance(raw, list):
                items = [(t["token"], t["logprob"]) for t in raw]
            else:
                return []
            return sorted(items, key=lambda x: x[1], reverse=True)
        except Exception as exc:
            log.debug("OllamaBackend.top_tokens error: %s", exc)
            return []


class LlamaCppBackend(LLMBackend):
    """
    Backend llama-cpp-python. Soporta logprobs nativamente.
    Descarga automáticamente el GGUF desde HuggingFace Hub si no está en caché.
    """

    # K de la tabla del aritmético (ver TOP_K_ARIT). El encoder, el decoder y el handshake lo leen de aquí;
    # los experimentos pueden cambiarlo por instancia.
    top_k_arit: int = TOP_K_ARIT

    # Candado del modelo (ver src/bloqueo.py): una sola operación completa de codificar o decodificar a la vez.
    lock = threading.RLock()

    def __init__(self, modelo: str, cache_dir: str = "/app/.cache/huggingface"):
        from llama_cpp import Llama

        entry = GGUF_MODELS.get(modelo)
        if not entry:
            raise ValueError(
                f"Modelo '{modelo}' no mapeado. Opciones: {list(GGUF_MODELS)}"
            )
        repo_id, filename = entry
        n_threads = int(os.getenv("LLM_THREADS", "0")) or min(4, os.cpu_count() or 1)
        log.info("LlamaCpp: cargando %s / %s ...", repo_id, filename)
        self._llm = Llama.from_pretrained(
            repo_id=repo_id,
            filename=filename,
            cache_dir=cache_dir,
            n_ctx=512,
            # Medido: los logits son idénticos bit a bit con 1/2/4/8 hilos; 4 hilos ≈ 2.2x más rápido.
            n_threads=n_threads,
            n_threads_batch=n_threads,
            logits_all=True,
            verbose=False,
        )
        log.info("LlamaCpp: modelo listo.")
        n = self._llm.n_vocab()
        self._vocab_bytes: list[bytes] = [self._llm.detokenize([i]) for i in range(n)]
        self._vocab_table: list[str] = [
            normalize_token(b.decode("utf-8", errors="replace")) for b in self._vocab_bytes
        ]
        # Qwen no agrega BOS al tokenizar: usamos uno explícito como inicio de bloque
        self._bos: int = self._llm.token_bos()
        log.info("LlamaCpp: vocab table construida (%d entradas).", n)

    def reset(self) -> None:
        """Limpia el KV cache para garantizar determinismo entre mensajes."""
        self._llm.reset()

    def next_token(self, text: str) -> str:
        """Primer token del texto según el tokenizador interno del modelo."""
        try:
            ids = self._llm.tokenize(text.encode("utf-8"), add_bos=False, special=False)
            if ids:
                return self._vocab_table[ids[0]]
        except Exception as exc:
            log.debug("next_token error: %s", exc)
        return text[0] if text else ""

    def tokenize_text(self, text: str) -> List[str]:
        """
        Tokeniza el texto completo con el tokenizador del modelo.
        Retorna la lista de strings de tokens (normalizados, sin prefijos ▁/Ġ).
        """
        return [tok for tok, _ in self.tokenize_with_ids(text)]

    def tokenize_with_ids(self, text: str) -> List[Tuple[str, int]]:
        """Tokeniza y retorna pares (token_str_normalizado, vocab_id)."""
        ids = self._llm.tokenize(text.encode("utf-8"), add_bos=False, special=False)
        return [(self._vocab_table[id_], id_) for id_ in ids]

    def id_to_token(self, token_id: int) -> str:
        """Convierte un vocab ID al string del token normalizado."""
        return self._vocab_table[token_id]

    @property
    def vocab_size(self) -> int:
        return self._llm.n_vocab()

    @property
    def model_id(self) -> str:
        """Identidad del modelo cargado (archivo GGUF + tamaño) para el handshake."""
        path = getattr(self._llm, "model_path", "") or ""
        try:
            return f"{os.path.basename(path)}:{os.path.getsize(path)}"
        except OSError:
            return os.path.basename(path)

    def top_tokens(self, context: str) -> List[Tuple[str, float]]:
        try:
            out = self._llm(
                context,
                max_tokens=1,
                temperature=0,
                logprobs=TOP_K,
            )
            logprobs_obj = out["choices"][0].get("logprobs") or {}
            top = (logprobs_obj.get("top_logprobs") or [{}])[0]
            if isinstance(top, dict):
                # Convertir numpy.float32 → float Python
                items = [(k, float(v)) for k, v in top.items()]
            elif isinstance(top, list):
                # Formato alternativo: [(token, logprob), ...]
                items = [(t, float(p)) for t, p in top]
            else:
                log.warning("top_logprobs formato inesperado: %s", type(top))
                items = []
            return sorted(items, key=lambda x: x[1], reverse=True)
        except Exception as exc:
            log.warning("LlamaCppBackend.top_tokens error: %s", exc)
            return []

    # ── Camino por IDs (encoder y decoder comparten esta lógica) ───────────────

    def _row_top(self, row, k: int | None = None) -> List[Tuple[int, float]]:
        """Logits [vocab] → top-K (token_id, logprob) ordenado desc. Usado por encoder y decoder.

        k=None usa TOP_K (esquema por rank); el aritmético pasa `top_k_arit`. La lista de K menor es
        siempre un prefijo de la de K mayor (mismo orden estable)."""
        import numpy as np
        arr = np.asarray(row, dtype=np.float32)
        k = min(k or TOP_K, len(arr))
        idx = np.argpartition(arr, -k)[-k:]
        idx = idx[np.argsort(-arr[idx], kind="stable")]
        m = float(arr[idx[0]])
        log_z = m + float(np.log(np.exp(arr - m).sum(dtype=np.float64)))
        return [(int(i), float(arr[i]) - log_z) for i in idx]

    def _last_row_top(self, k: int | None = None) -> List[Tuple[int, float]]:
        return self._row_top(self._llm.scores[self._llm.n_tokens - 1], k)

    def start_block(self, k: int | None = None) -> List[Tuple[int, float]]:
        """Decoder: inicia un bloque (KV limpio + BOS) y devuelve el top-K del primer token."""
        self._llm.reset()
        self._llm.eval([self._bos])
        return self._last_row_top(k)

    def advance(self, token_id: int, k: int | None = None) -> List[Tuple[int, float]]:
        """Decoder: agrega un token al contexto y devuelve el top-K del siguiente."""
        self._llm.eval([token_id])
        return self._last_row_top(k)

    def id_to_bytes(self, token_id: int) -> bytes:
        """Bytes crudos del token (evita perder bytes parciales de UTF-8 multi-token)."""
        return self._vocab_bytes[token_id]


class LlamaCppPodadoBackend(LlamaCppBackend):
    """
    Igual que LlamaCppBackend pero evalúa un GGUF con el vocabulario podado (src/vocab_prune.py).

    - El tokenizador original (vocab_only, sin pesos) sigue tokenizando; los IDs se mapean a los
      del modelo podado. Un token podado se re-expresa con los tokens conservados más largos
      (siempre existen los 256 bytes), así que cualquier texto es representable.
    - Todo lo que expone el backend (top-K, IDs, bytes, vocab_size) usa IDs del modelo podado;
      el payload (OOV de id_bits) pasa a ser más corto.
    - Ambos nodos deben usar el mismo GGUF podado (model_id lo distingue).
    """

    def __init__(self, orig_path: str, podado_path: str):
        import json
        import numpy as np
        from llama_cpp import Llama

        meta = json.load(open(podado_path + ".keep.json", encoding="utf-8"))
        keep: list[int] = meta["keep"]
        n_threads = int(os.getenv("LLM_THREADS", "0")) or min(4, os.cpu_count() or 1)
        log.info("LlamaCpp podado: %s (%d tokens de %d)", os.path.basename(podado_path),
                 len(keep), meta["n_orig"])
        self._tok = Llama(model_path=orig_path, vocab_only=True, verbose=False)
        self._llm = Llama(model_path=podado_path, n_ctx=512, n_threads=n_threads,
                          n_threads_batch=n_threads, logits_all=True, verbose=False)
        n_orig = self._tok.n_vocab()
        if n_orig != meta["n_orig"] or self._llm.n_vocab() != len(keep):
            raise ValueError("GGUF podado inconsistente con el modelo original")
        orig_bytes = [self._tok.detokenize([i]) for i in range(n_orig)]
        self._orig2new = np.full(n_orig, -1, dtype=np.int32)
        self._orig2new[np.asarray(keep, dtype=np.int64)] = np.arange(len(keep), dtype=np.int32)
        self._orig_bytes = orig_bytes
        self._vocab_bytes = [orig_bytes[o] for o in keep]
        self._vocab_table = [
            normalize_token(b.decode("utf-8", errors="replace")) for b in self._vocab_bytes
        ]
        # bytes de cada token conservado → ID podado (para re-expresar los podados); solo no vacíos
        self._por_bytes: dict[bytes, int] = {
            b: i for i, b in enumerate(self._vocab_bytes) if b
        }
        self._maxlen = max(len(b) for b in self._por_bytes)
        missing = [x for x in range(256) if bytes([x]) not in self._por_bytes]
        if missing:
            raise ValueError(f"faltan {len(missing)} tokens de un byte en el vocabulario podado")
        self._bos = int(self._orig2new[self._tok.token_bos()])
        if self._bos < 0:
            raise ValueError("BOS no está en el vocabulario podado")
        self._podado_id = meta["huella"]

    def _expresar(self, b: bytes) -> List[int]:
        """Bytes de un token podado → IDs podados, con el prefijo conservado más largo cada vez."""
        out, pos = [], 0
        while pos < len(b):
            for L in range(min(self._maxlen, len(b) - pos), 0, -1):
                i = self._por_bytes.get(b[pos:pos + L])
                if i is not None:
                    out.append(i)
                    pos += L
                    break
        return out

    def tokenize_with_ids(self, text: str) -> List[Tuple[str, int]]:
        out: List[Tuple[str, int]] = []
        for oid in self._tok.tokenize(text.encode("utf-8"), add_bos=False, special=False):
            nid = int(self._orig2new[oid])
            ids = [nid] if nid >= 0 else self._expresar(self._orig_bytes[oid])
            out.extend((self._vocab_table[i], i) for i in ids)
        return out

    def next_token(self, text: str) -> str:
        toks = self.tokenize_with_ids(text[:64]) if text else []
        return toks[0][0] if toks else (text[0] if text else "")

    def reset(self) -> None:
        self._llm.reset()

    @property
    def vocab_size(self) -> int:
        return self._llm.n_vocab()

    @property
    def model_id(self) -> str:
        return f"{super().model_id}:podado-{self._podado_id}"


def build_backend(backend: str, modelo: str, ollama_host: str) -> LLMBackend:
    """Factory: crea el backend correcto según la variable de entorno BACKEND."""
    if backend == "llamacpp":
        podado = os.getenv("MODELO_PODADO")                      # ruta explícita (experimentos)
        poda = os.getenv("VOCAB_PODA", PODA_POR_DEFECTO).strip()  # nombre de lista en vocab/
        lista = (VOCAB_DIR / f"{VOCAB_FAMILIA[modelo]}.{poda}.json"
                 if modelo in VOCAB_FAMILIA and poda.lower() not in PODA_APAGADA else None)
        if podado or lista:
            from huggingface_hub import hf_hub_download
            repo_id, filename = GGUF_MODELS[modelo]
            orig = hf_hub_download(repo_id, filename, cache_dir=CACHE_HF)
            if not podado:
                if not lista.exists():
                    raise FileNotFoundError(f"No existe la lista de vocabulario {lista}")
                from src.vocab_prune import asegurar_podado
                podado = asegurar_podado(orig, str(lista), PODADO_DIR)
            return LlamaCppPodadoBackend(orig_path=orig, podado_path=podado)
        return LlamaCppBackend(modelo=modelo)
    return OllamaBackend(host=ollama_host, modelo=modelo)
