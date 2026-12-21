"""stdin'den 'KOD<TAB>ZAMAN<TAB>METIN' kayıtlarını (her satır bir kayıt, satır içi \\n) veri/ham.jsonl'a ekler."""
import json, sys
veri = sys.stdin.read().splitlines()
with open(__file__.replace("ham_ekle.py", "ham.jsonl"), "a", encoding="utf-8") as f:
    n = 0
    for k in veri:
        k = k.strip("\n")
        if not k.strip():
            continue
        kod, zaman, metin = k.split("\t", 2)
        f.write(json.dumps({"kod": kod.strip(), "zaman": zaman.strip(), "metin": metin.replace("\\n", "\n")}, ensure_ascii=False) + "\n")
        n += 1
print(n, "kayıt eklendi")
