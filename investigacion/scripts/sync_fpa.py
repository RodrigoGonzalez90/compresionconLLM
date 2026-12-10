import glob, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import llama_cpp
path = glob.glob("/app/.cache/huggingface/models--Qwen--Qwen2.5-1.5B-Instruct-GGUF/snapshots/*/qwen2.5-1.5b-instruct-q4_k_m.gguf")[0]
llama_cpp.Llama.from_pretrained = classmethod(lambda cls, repo_id, filename, cache_dir=None, **kw: cls(model_path=path, **kw))
from src.llm_backend import LlamaCppBackend
from src.sync import Sincronizador
os.environ["LLM_THREADS"] = "4"; a = Sincronizador(LlamaCppBackend("qwen2.5:1.5b"))
os.environ["LLM_THREADS"] = "1"; b = Sincronizador(LlamaCppBackend("qwen2.5:1.5b"))
pa, pb = a.perfil(), b.perfil()
print("fpa", pa["fpa"], pb["fpa"], "iguales:", pa["fpa"] == pb["fpa"])
print("evaluar_rapido:", a.evaluar_rapido({**pb, "instancia": "otro"}))
print("remoto sin fpa:", a.evaluar_rapido({k: v for k, v in {**pb, "instancia": "otro"}.items() if k != "fpa"}))
