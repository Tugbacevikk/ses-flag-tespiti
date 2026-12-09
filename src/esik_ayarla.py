"""Flag modeli için tür başına karar eşiği seçer (yeniden eğitim yok). DOĞRULAMA cümlelerinde (testte değil) her tür
için "flag yok"a karşı ne kadar öne geçeceğini dener, esnek F1'i en yüksek yapanı seçer.

    python src/esik_ayarla.py modeller/flag-model-kendi-v2 --veri data/bilou/gercek_v3.jsonl ...
    python src/esik_ayarla.py modeller/flag-model-kendi-v2+modeller/flag-model-kendi-v2d --veri ...   # iki modelin ortalaması

Tek model: klasöre esikler.json yazar; FlagModeli (backend dahil) onu kendiliğinden kullanır. Topluluk: ilk modelin
klasörüne toplu_esikler.json. Etkisini testte görmek için karsilastir.py (esikler.json'u okur; --esiksiz ile kapalı).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from degerlendir import TURLER  # noqa: E402
from baglam import baglam_ekle  # noqa: E402
from egit import diyalog_id, oku  # noqa: E402
from karsilastir import skorla  # noqa: E402
from stt_bicimi import satiri_cevir  # noqa: E402
from tahmin import Topluluk, model_ac, topluluk_adi  # noqa: E402

IZGARA = [-3.0, -2.0, -1.5, -1.0, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0]  # eksi: daha temkinli


def ozet(s: dict) -> str:
    return " · ".join(f"{t} {s['f1'][t]:.3f}" for t in TURLER if s["f1"][t] is not None) + \
        f" · cümle %{100 * s['cumle']:.1f} · yanlış alarm {s['yanlis']} · kaçırılan {s['kacan']}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="klasör ya da klasör1+klasör2 (ortalama)")
    ap.add_argument("--veri", nargs="+", required=True)
    ap.add_argument("--onnx", default="model-int8.onnx")
    a = ap.parse_args()

    klasorler = a.model.split("+")
    bolum = json.loads((Path(klasorler[0]) / "bolum.json").read_text(encoding="utf-8"))
    tum = [s for y in a.veri for s in oku(y)]
    baglam_ekle(tum, 30)  # bağlamlı model önceki sırayı görsün (bağlamsız model kullanmaz)
    satirlar = [s for s in tum if bolum.get(diyalog_id(s["id"])) == "dogrulama"
                and s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    satirlar = [x for x in (satiri_cevir(s) for s in satirlar) if x["tokenler"]]
    if not satirlar:
        sys.exit("doğrulama cümlesi yok (bolum.json bu veriyle mi üretildi?)")
    model = model_ac(a.model, onnx=a.onnx or None, esikler={})
    cumleler = [s["tokenler"] for s in satirlar]
    baglamlar = [s.get("baglam", []) for s in satirlar]
    olas = []
    for i in range(0, len(cumleler), 32):
        olas += model.kelime_olasiliklari(cumleler[i: i + 32], baglamlar[i: i + 32])
    once = skorla(satirlar, model.coz(cumleler, olas, {}))
    print(f"{len(satirlar)} doğrulama cümlesi\neşiksiz:  {ozet(once)}")

    esik = {t: 0.0 for t in TURLER}
    for _ in range(2):  # türler birbirini etkiler (bir kelime tek türe gider): iki tur
        for tur in TURLER:
            en_iyi, en_skor = esik[tur], -1.0
            for b in IZGARA:
                s = skorla(satirlar, model.coz(cumleler, olas, {**esik, tur: b}))
                f = s["f1"][tur] or 0.0
                if f > en_skor + 1e-9:
                    en_iyi, en_skor = b, f
            esik[tur] = en_iyi
    sonra = skorla(satirlar, model.coz(cumleler, olas, esik))
    print(f"eşikli:   {ozet(sonra)}\nseçilen eşikler: {esik}")
    if isinstance(model, Topluluk):
        yol = Path(klasorler[0]) / "toplu_esikler.json"
        hepsi = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
        hepsi[topluluk_adi(klasorler)] = esik
        yol.write_text(json.dumps(hepsi, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        yol = Path(klasorler[0]) / "esikler.json"
        yol.write_text(json.dumps(esik, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"kaydedildi → {yol}  (testte ölçmek için: karsilastir.py)")


if __name__ == "__main__":
    main()
