"""Flag modelini bir veri dosyasında değerlendirir: katı + esnek ölçüm ve hata örnekleri.

    python src/degerlendir.py modeller/flag-model --veri data/bilou/gercek_kontrollu.jsonl data/bilou/diyaloglar.jsonl
    python src/degerlendir.py modeller/flag-model --veri ... --onnx model-int8.onnx --ornek 10

KATI : öbek tam aynı sınırlarda ve aynı türde bulunmalı (egit.py'deki seqeval ölçümü).
ESNEK: aynı türde ve en az bir kelimesi örtüşen öbek yeterli. "Cümlede şikâyet var mı?" sorusuna yakın.
Katı ile esnek arasındaki fark büyükse model öbeği BULUYOR ama sınırını kaydırıyor; esnek de düşükse KAÇIRIYOR.

Varsayılan: yalnızca egit.py'nin test kümesindeki diyaloglar (bolum.json), STT (mihu) biçimine çevrilmiş olarak.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from egit import diyalog_id, oku  # noqa: E402
from stt_bicimi import satiri_cevir  # noqa: E402

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")


def karsilastir(gercek: list[dict], tahmin: list[dict]) -> dict:
    """Bir cümlenin gerçek ve tahmin öbekleri → sayılar ve hata türleri."""
    def ortusur(a, b):
        return a["tur"] == b["tur"] and a["bas"] <= b["bit"] and b["bas"] <= a["bit"]

    def ayni(a, b):
        return a["tur"] == b["tur"] and a["bas"] == b["bas"] and a["bit"] == b["bit"]

    sonuc = {"katı_dogru": [], "esnek_dogru_tahmin": [], "esnek_bulunan_gercek": [],
             "kacirilan": [], "yanlis_alarm": [], "sinir_farki": []}
    for t in tahmin:
        if any(ayni(t, g) for g in gercek):
            sonuc["katı_dogru"].append(t)
        if any(ortusur(t, g) for g in gercek):
            sonuc["esnek_dogru_tahmin"].append(t)
            if not any(ayni(t, g) for g in gercek):
                sonuc["sinir_farki"].append((next(g for g in gercek if ortusur(t, g)), t))
        else:
            sonuc["yanlis_alarm"].append(t)
    for g in gercek:
        if any(ortusur(t, g) for t in tahmin):
            sonuc["esnek_bulunan_gercek"].append(g)
        else:
            sonuc["kacirilan"].append(g)
    return sonuc


def oran(a: int, b: int) -> float:
    return a / b if b else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--veri", nargs="+", required=True)
    ap.add_argument("--onnx", help="ör. model-int8.onnx; boş: PyTorch")
    ap.add_argument("--hepsi", action="store_true", help="test kümesiyle sınırlama (eğitimde görülen veri de dahil!)")
    ap.add_argument("--orijinal-bicim", action="store_true", help="STT biçimine çevirme")
    ap.add_argument("--ham", action="store_true", help="toparlamasız ham model çıktısı (src/toparla.py kapalı)")
    ap.add_argument("--bosluk", type=int, default=2, help="toparlama: aynı tür öbekler arası en çok kaç kelimeyse birleşir")
    ap.add_argument("--ornek", type=int, default=6, help="her hata türünden gösterilecek örnek")
    a = ap.parse_args()

    from tahmin import FlagModeli

    satirlar = [s for y in a.veri for s in oku(y)]
    bolum_yolu = Path(a.klasor) / "bolum.json"
    if not a.hepsi:
        if not bolum_yolu.exists():
            sys.exit("bolum.json yok: hangi verinin testte olduğu bilinmiyor (--hepsi ile tüm veri, dikkatli yorumla)")
        bolum = json.loads(bolum_yolu.read_text(encoding="utf-8"))
        satirlar = [s for s in satirlar if bolum.get(diyalog_id(s["id"])) == "test"]
    satirlar = [s for s in satirlar if s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    if not a.orijinal_bicim:
        satirlar = [satiri_cevir(s) for s in satirlar]
    satirlar = [s for s in satirlar if s["tokenler"]]
    if not satirlar:
        sys.exit("değerlendirilecek satır yok")

    m = FlagModeli(a.klasor, onnx=a.onnx, toparla=not a.ham, toparla_bosluk=a.bosluk)
    tahminler = []
    for i in range(0, len(satirlar), 32):
        tahminler += m.etiketle([s["tokenler"] for s in satirlar[i: i + 32]])

    sayac: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    ornekler: dict[str, list] = defaultdict(list)
    cumle_dogru = cumle_toplam = 0
    for s, et in zip(satirlar, tahminler):
        g = bilou_to_spans(s["tokenler"], s["etiketler"])
        t = bilou_to_spans(s["tokenler"], et)
        k = karsilastir(g, t)
        for tur in TURLER:
            sayac[tur]["gercek"] += sum(x["tur"] == tur for x in g)
            sayac[tur]["tahmin"] += sum(x["tur"] == tur for x in t)
            sayac[tur]["katı"] += sum(x["tur"] == tur for x in k["katı_dogru"])
            sayac[tur]["esnek_p"] += sum(x["tur"] == tur for x in k["esnek_dogru_tahmin"])
            sayac[tur]["esnek_r"] += sum(x["tur"] == tur for x in k["esnek_bulunan_gercek"])
        # cümle düzeyi: hangi türlerin geçtiği doğru mu (arayüzdeki "bu cümlede şikâyet var" bilgisi)
        cumle_toplam += 1
        cumle_dogru += {x["tur"] for x in g} == {x["tur"] for x in t}
        metin = " ".join(s["tokenler"])
        for x in k["kacirilan"]:
            ornekler["kacirilan"].append((x["tur"], x["metin"], metin))
        for x in k["yanlis_alarm"]:
            ornekler["yanlis_alarm"].append((x["tur"], x["metin"], metin))
        for gx, tx in k["sinir_farki"]:
            ornekler["sinir_farki"].append((gx["tur"], f"doğru: «{gx['metin']}»  model: «{tx['metin']}»", metin))

    print(f"\n{len(satirlar)} müşteri cümlesi ({'test kümesi' if not a.hepsi else 'TÜM veri'}, "
          f"{'orijinal' if a.orijinal_bicim else 'STT'} biçimi, {a.onnx or 'pytorch'})\n")
    print(f"{'tür':9s} {'gerçek':>7s} {'tahmin':>7s} | {'KATI P':>7s} {'R':>6s} {'F1':>6s} | {'ESNEK P':>8s} {'R':>6s} {'F1':>6s}")
    for tur in TURLER:
        c = sayac[tur]
        kp, kr = oran(c["katı"], c["tahmin"]), oran(c["katı"], c["gercek"])
        ep, er = oran(c["esnek_p"], c["tahmin"]), oran(c["esnek_r"], c["gercek"])
        kf, ef = oran(2 * kp * kr, kp + kr), oran(2 * ep * er, ep + er)
        print(f"{tur:9s} {c['gercek']:7d} {c['tahmin']:7d} | {kp:7.2f} {kr:6.2f} {kf:6.2f} | {ep:8.2f} {er:6.2f} {ef:6.2f}")
    print(f"\nCümle düzeyi (geçen flag türleri tam doğru): %{100 * cumle_dogru / cumle_toplam:.0f}")

    rng = random.Random(0)
    basliklar = {"kacirilan": "KAÇIRILAN (veride var, model bulmadı)",
                 "yanlis_alarm": "YANLIŞ ALARM (model buldu, veride yok)",
                 "sinir_farki": "SINIR FARKI (aynı yer, farklı uzunluk)"}
    for ad, baslik in basliklar.items():
        liste = ornekler[ad]
        print(f"\n--- {baslik}: {len(liste)}")
        for tur, oz, metin in rng.sample(liste, min(a.ornek, len(liste))):
            print(f"  [{tur}] {oz}\n      {metin[:150]}")


if __name__ == "__main__":
    main()
