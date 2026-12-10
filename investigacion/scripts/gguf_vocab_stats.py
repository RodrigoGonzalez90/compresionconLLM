import sys, unicodedata, collections
from gguf import GGUFReader

def bytes_to_unicode():
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs = bs[:]; n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b); cs.append(256 + n); n += 1
    return {chr(c): b for b, c in zip(bs, cs)}

U2B = bytes_to_unicode()
r = GGUFReader(sys.argv[1])
toks = [bytes(t).decode("utf-8") for t in (r.fields["tokenizer.ggml.tokens"].parts[i] for i in r.fields["tokenizer.ggml.tokens"].data)]
ttype = [int(x) for x in r.fields["tokenizer.ggml.token_type"].contents()]

def tok_bytes(s):
    try:
        return bytes(U2B[c] for c in s)
    except KeyError:
        return None

def allowed(ch):
    cp = ord(ch)
    if cp < 0x250 or 0x2000 <= cp <= 0x206F or 0x20A0 <= cp <= 0x20CF or cp in (0x2122, 0x2190, 0x2192, 0x2022):
        return True
    return False

cnt = collections.Counter(); kept = []
for i, s in enumerate(toks):
    if ttype[i] == 5:
        cnt["unused"] += 1; continue
    if ttype[i] in (3, 4):
        cnt["special"] += 1; kept.append(i); continue
    b = tok_bytes(s)
    if b is None:
        cnt["no_bytes"] += 1; continue
    if len(b) == 1:
        cnt["byte1"] += 1; kept.append(i); continue
    try:
        u = b.decode("utf-8")
    except UnicodeDecodeError:
        cnt["frag_utf8"] += 1; continue
    if all(allowed(c) for c in u):
        cnt["latin"] += 1; kept.append(i)
    else:
        cnt["otros"] += 1
print(dict(cnt)); print("conservados", len(kept), f"({100*len(kept)/len(toks):.1f}%)")
# bytes unicos 1-byte cubiertos
singles = {tok_bytes(toks[i]) for i in kept if tok_bytes(toks[i]) and len(tok_bytes(toks[i])) == 1}
print("bytes distintos cubiertos:", len(singles), "/ 256")
