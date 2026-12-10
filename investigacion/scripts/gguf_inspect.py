import sys, collections
from gguf import GGUFReader
r = GGUFReader(sys.argv[1])
for name in ("token_embd.weight", "output.weight", "output_norm.weight"):
    for t in r.tensors:
        if t.name == name:
            print(name, t.shape.tolist(), t.tensor_type.name, "bytes", t.n_bytes, "data", t.data.shape, t.data.dtype)
print("n_tensors", len(r.tensors), "total MB", sum(t.n_bytes for t in r.tensors) // 2**20)
for k, f in r.fields.items():
    if k.startswith("tokenizer.ggml") and k.split(".")[-1] in ("tokens", "merges", "token_type", "scores"):
        print(k, "len", len(f.data))
    elif k.startswith("tokenizer") or "vocab" in k or "embedding_length" in k or "block_count" in k or k == "general.architecture":
        try:
            v = f.contents()
        except Exception:
            v = "?"
        print(k, str(v)[:90])
tt = r.fields["tokenizer.ggml.token_type"]
print("token_type counts", collections.Counter(int(x) for x in tt.contents()))
