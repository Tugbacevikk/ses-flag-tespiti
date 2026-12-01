"""YODAS altyazılarından (gerçek, kendiliğinden konuşma) eğitim METNİ hazırlar; etiketi Gemini v2 kurallarıyla verir.

Neden: modelin eğitim verisi düzgün yazılmış cümleler; gerçek seste günlük dille anlatılan şikâyeti kaçırıyor
(«iki gün sonra kuruluma gelir dedi bir oldu iki oldu üç») ve konu dışı «şikayet/iptal/mağdur» geçen cümleye
yanlış alarm veriyor («mağdurun şikayette bulunarak dava açması», «kurul düzenlemesini iptal etti»).
tr100 otomatik altyazıları küçük harfli ve noktalamasız: STT çıktısına çok benzer.

    python src/yodas_metin.py --alt-kume tr100 --adet 1500
    python src/yeniden_etiketle.py --girdi data/raw/yodas.jsonl --cikti data/raw/yodas_v2.jsonl
    python src/donustur.py --girdi data/raw/yodas_v2.jsonl --cikti data/bilou/yodas_v2.jsonl

Sesini test için indirdiğimiz videolar (data/yodas/bulunan.jsonl) eğitime ALINMAZ (sızıntı olmasın).
Seçim: adayların yarısı «zor olumsuz» (anahtar kelime var ama çağrı bağlamı yok), yarısı bağlamlı adaylar.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from yodas_ara import BAGLAM, CIKTI, _kucuk  # noqa: E402

KOK = Path(__file__).parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--alt-kume", default="tr100")
    ap.add_argument("--adet", type=int, default=1500)
    ap.add_argument("--cikti", default=str(KOK / "data" / "raw" / "yodas.jsonl"))
    ap.add_argument("--tohum", type=int, default=7)
    a = ap.parse_args()

    adaylar = [json.loads(l) for l in (CIKTI / f"adaylar_{a.alt_kume}.jsonl").open(encoding="utf-8")]
    test_video = set()
    if (CIKTI / "bulunan.jsonl").exists():
        test_video = {json.loads(l)["video"] for l in (CIKTI / "bulunan.jsonl").open(encoding="utf-8")}
    adaylar = [x for x in adaylar if x["video"] not in test_video]
    gorulen, tekil = set(), []
    for x in adaylar:  # komşu kesitler aynı metni paylaşır: tekrarları at
        anahtar = x["baglam_metni"].strip().lower()
        if anahtar not in gorulen and len(anahtar.split()) >= 5:
            gorulen.add(anahtar)
            tekil.append(x)
    baglamli = [x for x in tekil if BAGLAM.search(_kucuk(x["baglam_metni"]))]
    baglamsiz = [x for x in tekil if not BAGLAM.search(_kucuk(x["baglam_metni"]))]
    rnd = random.Random(a.tohum)
    rnd.shuffle(baglamli)
    rnd.shuffle(baglamsiz)
    yari = a.adet // 2
    secilen = baglamli[: max(yari, a.adet - len(baglamsiz))] + baglamsiz[: max(yari, a.adet - len(baglamli))]
    secilen = secilen[: a.adet]
    yol = Path(a.cikti)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("w", encoding="utf-8") as f:
        for x in secilen:
            f.write(json.dumps({"id": f"yodas_{x['utt_id']}", "kaynak": f"yodas_{a.alt_kume}", "kaynak_id": x["utt_id"],
                                "video": x["video"], "lisans": "CC BY 3.0 (YODAS)",
                                "siralar": [{"konusmaci": "MUSTERI", "metin": x["baglam_metni"], "flagler": []}]},
                               ensure_ascii=False) + "\n")
    print(f"{len(adaylar)} aday (test videoları hariç {len(test_video)} video) → {len(tekil)} tekil metin "
          f"(bağlamlı {len(baglamli)}, bağlamsız/zor olumsuz {len(baglamsiz)}) → {len(secilen)} kayıt → {yol}")


if __name__ == "__main__":
    sys.exit(main())
