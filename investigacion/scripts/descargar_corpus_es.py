"""
Descarga el corpus de español para elegir el vocabulario podado (Wikipedia es completa + OPUS-100).

Los datos de entrenamiento de Qwen2.5 no son públicos: este corpus es un sustituto.
Salida: investigacion/datos/corpus_es/{wikipedia_es,opus100_es}/*.parquet  (~3,4 GB, no versionado)
"""
import os
from huggingface_hub import hf_hub_download

DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "datos", "corpus_es")
os.makedirs(DEST, exist_ok=True)
for i in range(13):
    f = f"20231101.es/train-{i:05d}-of-00013.parquet"
    print("wikipedia", f, flush=True)
    hf_hub_download("wikimedia/wikipedia", f, repo_type="dataset", local_dir=os.path.join(DEST, "wikipedia_es"))
print("opus-100", flush=True)
hf_hub_download("Helsinki-NLP/opus-100", "en-es/train-00000-of-00001.parquet", repo_type="dataset",
                local_dir=os.path.join(DEST, "opus100_es"))
print("listo")
