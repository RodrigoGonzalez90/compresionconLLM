"""
Descarga la muestra de español usada para elegir el vocabulario podado.

Fuentes (API de filas de Hugging Face datasets-server, sin bajar los datasets completos):
  - wikimedia/wikipedia (20231101.es): 24 bloques de 100 artículos en offsets al azar (semilla 1)
  - Helsinki-NLP/opus-100 (en-es): 40 bloques de 100 frases (subtítulos, español conversacional)
Salida: investigacion/datos/muestra_es.json  {"wiki": [...], "chat": [...]}
El offset aleatorio es determinista (semilla 1), pero el dataset remoto puede cambiar.
"""
import json, os, random, time, urllib.request

SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "datos", "muestra_es.json")


def get(url):
    for _ in range(3):
        try:
            return json.load(urllib.request.urlopen(url, timeout=60))
        except Exception:
            time.sleep(2)
    return None


rnd = random.Random(1)
wiki, chat = [], []
for off in sorted(rnd.sample(range(0, 1_900_000, 100), 24)):
    d = get("https://datasets-server.huggingface.co/rows?dataset=wikimedia/wikipedia"
            f"&config=20231101.es&split=train&offset={off}&length=100")
    if d:
        wiki += [r["row"]["text"] for r in d["rows"]]
    time.sleep(0.3)
for off in sorted(rnd.sample(range(0, 900_000, 100), 40)):
    d = get("https://datasets-server.huggingface.co/rows?dataset=Helsinki-NLP/opus-100"
            f"&config=en-es&split=train&offset={off}&length=100")
    if d:
        chat += [r["row"]["translation"]["es"] for r in d["rows"]]
    time.sleep(0.3)
json.dump({"wiki": wiki, "chat": chat}, open(SALIDA, "w", encoding="utf-8"), ensure_ascii=False)
print("wiki", len(wiki), sum(map(len, wiki)) // 1024, "KB;  chat", len(chat), sum(map(len, chat)) // 1024, "KB")
