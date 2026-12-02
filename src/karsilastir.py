"""Birden çok flag modelini AYNI test cümleleriyle yan yana karşılaştırır (ör. BERTurk'lü v3 ile kendi modelimiz).

    python src/karsilastir.py modeller/flag-model-v3 modeller/flag-model-kendi \
        --veri data/bilou/gercek_v3.jsonl data/bilou/diyaloglar_v3.jsonl data/bilou/yodas_v3.jsonl data/bilou/diyaloglar_iade.jsonl

Test kümesi İLK modelin bolum.json'undan alınır ve hepsine uygulanır (adil karşılaştırma). Modeller farklı veriyle
eğitildiyse, ikinci modelin eğitim kümesine düşmüş cümleler olabilir: bu durumda uyarı yazılır.
Ölçüler (toparlanmış çıktı, ONNX int8): türe göre esnek F1, cümle düzeyi doğruluk, yanlış alarm, kaçırılan, hız.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from degerlendir import TURLER, karsilastir, oran  # noqa: E402
from egit import diyalog_id, oku  # noqa: E402
from stt_bicimi import satiri_cevir  # noqa: E402


def skorla(satirlar: list[dict], tahminler: list[list[str]]) -> dict:
    s = {t: {"g": 0, "t": 0, "p": 0, "r": 0} for t in TURLER}
    yanlis = kacan = cumle = 0
    for x, et in zip(satirlar, tahminler):
        g, t = bilou_to_spans(x["tokenler"], x["etiketler"]), bilou_to_spans(x["tokenler"], et)
        k = karsilastir(g, t)
        for tur in TURLER:
            s[tur]["g"] += sum(y["tur"] == tur for y in g)
            s[tur]["t"] += sum(y["tur"] == tur for y in t)
            s[tur]["p"] += sum(y["tur"] == tur for y in k["esnek_dogru_tahmin"])
            s[tur]["r"] += sum(y["tur"] == tur for y in k["esnek_bulunan_gercek"])
        yanlis += len(k["yanlis_alarm"])
        kacan += len(k["kacirilan"])
        cumle += {y["tur"] for y in g} == {y["tur"] for y in t}
    f1 = {}
    for tur in TURLER:
        p, r = oran(s[tur]["p"], s[tur]["t"]), oran(s[tur]["r"], s[tur]["g"])
        f1[tur] = oran(2 * p * r, p + r) if s[tur]["g"] else None
    return {"f1": f1, "gercek": {t: s[t]["g"] for t in TURLER}, "cumle": cumle / max(len(satirlar), 1),
            "yanlis": yanlis, "kacan": kacan}


def main() -> None:
    from tahmin import FlagModeli

    ap = argparse.ArgumentParser()
    ap.add_argument("modeller", nargs="+")
    ap.add_argument("--veri", nargs="+", required=True)
    ap.add_argument("--onnx", default="model-int8.onnx", help="boş bırakmak için --onnx ''")
    a = ap.parse_args()

    bolum = json.loads((Path(a.modeller[0]) / "bolum.json").read_text(encoding="utf-8"))
    satirlar = [s for y in a.veri for s in oku(y)]
    satirlar = [s for s in satirlar if bolum.get(diyalog_id(s["id"])) == "test"
                and s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    satirlar = [x for x in (satiri_cevir(s) for s in satirlar) if x["tokenler"]]
    if not satirlar:
        sys.exit("test cümlesi yok (bolum.json bu veriyle mi üretildi?)")
    for m in a.modeller[1:]:
        b = Path(m) / "bolum.json"
        if b.exists():
            diger = json.loads(b.read_text(encoding="utf-8"))
            sizan = sum(diger.get(diyalog_id(s["id"])) == "egitim" for s in satirlar)
            if sizan:
                print(f"UYARI: {m} bu test cümlelerinin {sizan} tanesini eğitimde görmüş; karşılaştırma ona avantajlı.")

    sonuc = {}
    for m in a.modeller:
        model = FlagModeli(m, onnx=a.onnx or None)
        t0 = time.perf_counter()
        tahmin = []
        for i in range(0, len(satirlar), 32):
            tahmin += model.etiketle([s["tokenler"] for s in satirlar[i: i + 32]])
        ms = 1000 * (time.perf_counter() - t0) / len(satirlar)
        sonuc[m] = {**skorla(satirlar, tahmin), "ms": ms}

    adlar = [Path(m).name for m in a.modeller]
    gen = max(14, *(len(x) for x in adlar))
    print(f"\n{len(satirlar)} test cümlesi (müşteri, STT biçimi, {a.onnx or 'pytorch'}); örnek sayısı: "
          + ", ".join(f"{t} {sonuc[a.modeller[0]]['gercek'][t]}" for t in TURLER))
    print(f"{'':24s}" + "".join(f"{x:>{gen}s}" for x in adlar))
    for tur in TURLER:
        print(f"{'esnek F1 ' + tur:24s}" + "".join(
            f"{(f'{sonuc[m]['f1'][tur]:.2f}' if sonuc[m]['f1'][tur] is not None else '—'):>{gen}s}" for m in a.modeller))
    print(f"{'cümle düzeyi doğru':24s}" + "".join(f"{f'%{100 * sonuc[m]['cumle']:.0f}':>{gen}s}" for m in a.modeller))
    print(f"{'yanlış alarm':24s}" + "".join(f"{sonuc[m]['yanlis']:>{gen}d}" for m in a.modeller))
    print(f"{'kaçırılan':24s}" + "".join(f"{sonuc[m]['kacan']:>{gen}d}" for m in a.modeller))
    print(f"{'ms / cümle (CPU)':24s}" + "".join(f"{sonuc[m]['ms']:>{gen}.1f}" for m in a.modeller))


if __name__ == "__main__":
    sys.exit(main())
