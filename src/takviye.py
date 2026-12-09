"""Gemini'nin KAÇIRDIĞI flag'leri öğretmen modelle tamamlar (halk ağzı verisi için).

Halk ağzı diyaloglarında Gemini etiketleyicisi şikâyetlerin çoğunu bulamadı (diyalog başına ~1,1; normalde ~3,5).
Öğretmen (BERTurk, flag-model-v3) ise "yatak yere yapışıyor öyle dandik bir yatak" gibi şikâyetleri yakalıyor.
Bu araç müşteri sıralarını öğretmene okutur; öğretmenin EMİN olduğu ve mevcut hiçbir etiketle ÇAKIŞMAYAN öbekleri
ekler. Mevcut etiketlere dokunmaz (yalnız ekler). Hangi satıra ne eklendiğini örneklerle raporlar.

    python src/takviye.py data/bilou/diyaloglar_halk_giden.jsonl --cikti data/bilou/diyaloglar_halk_giden_tk.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402


def obekleri_yaz(n: int, obekler: list[dict]) -> list[str]:
    et = ["O"] * n
    for o in obekler:
        b, e, t = o["bas"], o["bit"], o["tur"]
        if b == e:
            et[b] = f"U-{t}"
        else:
            et[b], et[e] = f"B-{t}", f"L-{t}"
            for i in range(b + 1, e):
                et[i] = f"I-{t}"
    return et


def takviye(satirlar: list[dict], ogretmen, turler: set[str], esik: float, en_az_kelime: int,
            toplu: int = 32) -> tuple[list[dict], Counter, list[tuple[str, str, str]]]:
    musteri = [i for i, s in enumerate(satirlar) if s.get("konusmaci", "MUSTERI") == "MUSTERI" and s["tokenler"]]
    sayac, ornekler = Counter(), []
    cikti = [dict(s) for s in satirlar]
    for k in range(0, len(musteri), toplu):
        grup = musteri[k: k + toplu]
        cumleler = [satirlar[i]["tokenler"] for i in grup]
        olasilik = ogretmen.kelime_olasiliklari(cumleler)
        tahmin = ogretmen.etiketle(cumleler)
        for i, p, et in zip(grup, olasilik, tahmin):
            s = satirlar[i]
            mevcut = bilou_to_spans(s["tokenler"], s["etiketler"])
            dolu = {j for o in mevcut for j in range(o["bas"], o["bit"] + 1)}
            yeni = []
            for o in bilou_to_spans(s["tokenler"], et):
                araligi = range(o["bas"], o["bit"] + 1)
                if o["tur"] not in turler or len(araligi) < en_az_kelime or dolu & set(araligi):
                    continue
                guven = float(np.mean(p[o["bas"]: o["bit"] + 1].max(-1)))
                if guven < esik:
                    sayac[f"dusuk_guven_{o['tur']}"] += 1
                    continue
                yeni.append(o)
                sayac[o["tur"]] += 1
                if len(ornekler) < 15:
                    ornekler.append((o["tur"], " ".join(s["tokenler"][o["bas"]: o["bit"] + 1]), " ".join(s["tokenler"])))
            if yeni:
                cikti[i]["etiketler"] = obekleri_yaz(len(s["tokenler"]), mevcut + yeni)
                cikti[i]["takviye"] = len(yeni)
    return cikti, sayac, ornekler


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("girdi")
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--ogretmen", default="modeller/flag-model-v3")
    ap.add_argument("--onnx", default="model-int8.onnx")
    ap.add_argument("--turler", nargs="+", default=["SIKAYET"], help="eklenecek türler (varsayılan yalnız ŞİKAYET)")
    ap.add_argument("--esik", type=float, default=0.8, help="öbek kelimelerinin ortalama güveni en az bu olmalı")
    ap.add_argument("--en-az-kelime", type=int, default=2, help="tek kelimelik öbekleri ekleme (gürültü)")
    a = ap.parse_args()

    from tahmin import FlagModeli

    ogretmen = FlagModeli(a.ogretmen, onnx=a.onnx or None, esikler={})
    satirlar = [json.loads(l) for l in Path(a.girdi).open(encoding="utf-8") if l.strip()]
    cikti, sayac, ornekler = takviye(satirlar, ogretmen, set(a.turler), a.esik, a.en_az_kelime)
    with Path(a.cikti).open("w", encoding="utf-8") as f:
        for s in cikti:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    once = Counter(o["tur"] for s in satirlar for o in bilou_to_spans(s["tokenler"], s["etiketler"]))
    sonra = Counter(o["tur"] for s in cikti for o in bilou_to_spans(s["tokenler"], s["etiketler"]))
    print(f"{len(satirlar)} satır · eklenen öbek: {dict((k, v) for k, v in sayac.items() if not k.startswith('dusuk'))}"
          f" · düşük güvenle atlanan: {sum(v for k, v in sayac.items() if k.startswith('dusuk'))}")
    print(f"flag sayısı önce: {dict(once)}  →  sonra: {dict(sonra)}")
    print("\nÖrnek eklenenler (tür · öbek · satır):")
    for t, o, s in ornekler:
        print(f"  {t:8} · {o}\n           ↳ {s}")
    print(f"\n→ {a.cikti}")


if __name__ == "__main__":
    main()
