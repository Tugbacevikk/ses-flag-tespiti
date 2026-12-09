"""BILOU dosyalarında etiketsiz kalmış AÇIK küfürleri (kufur_sozluk) KÜFÜR olarak işaretler.

09.12: halk ağzı diyaloglarında Gemini "ulan"ı çoğu yerde etiketlemedi; bu veriyle eğitilen v4d "ulan"ı unuttu
(KÜFÜR olasılığı v4b'de %98, v4d'de %30). Yalnız "O" olan kelimelere dokunur (başka bir öbeğin içindeyse değil),
yalnız müşteri sıralarında. Yedek: <dosya>.yedek

    python src/kufur_tamamla.py data/bilou/diyaloglar_halk_giden_tk.jsonl data/bilou/diyaloglar_groq.jsonl ...
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from kufur_sozluk import kufur_bul  # noqa: E402


def tamamla(satir: dict) -> list[str]:
    """Eklenen küfür öbeklerinin metinleri (satır yerinde değişir)."""
    if satir.get("konusmaci", "MUSTERI") != "MUSTERI":
        return []
    et, eklenen = satir["etiketler"], []
    for b, e in kufur_bul(satir["tokenler"]):
        if all(x == "O" for x in et[b: e + 1]):
            if b == e:
                et[b] = "U-KUFUR"
            else:
                et[b], et[e] = "B-KUFUR", "L-KUFUR"
                for i in range(b + 1, e):
                    et[i] = "I-KUFUR"
            eklenen.append(" ".join(satir["tokenler"][b: e + 1]))
    return eklenen


def main() -> None:
    for y in sys.argv[1:]:
        yol = Path(y)
        satirlar = [json.loads(l) for l in yol.open(encoding="utf-8") if l.strip()]
        sayac = Counter()
        for s in satirlar:
            for k in tamamla(s):
                sayac[k.lower()] += 1
        if sayac:
            shutil.copy(yol, yol.with_suffix(yol.suffix + ".yedek"))
            with yol.open("w", encoding="utf-8") as f:
                for s in satirlar:
                    f.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"{y}: {sum(sayac.values())} küfür eklendi  {dict(sayac.most_common(8))}")


if __name__ == "__main__":
    main()
