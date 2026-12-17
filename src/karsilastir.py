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
from baglam import baglam_ekle  # noqa: E402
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


def hatalari_yaz(satirlar: list[dict], tahminler: list[list[str]], adet: int) -> None:
    """Yanlış alarm ve kaçırılan öbekler, cümle ve bir önceki sıra (bağlam) ile: hata çözümlemesi için."""
    yanlis, kacan = [], []
    for x, et in zip(satirlar, tahminler):
        g, t = bilou_to_spans(x["tokenler"], x["etiketler"]), bilou_to_spans(x["tokenler"], et)
        k = karsilastir(g, t)
        cumle, onceki = " ".join(x["tokenler"]), " ".join(x.get("baglam") or [])[-120:]
        yanlis += [(y, g, cumle, onceki, x["id"]) for y in k["yanlis_alarm"]]
        kacan += [(y, t, cumle, onceki, x["id"]) for y in k["kacirilan"]]
    for baslik, liste in (("YANLIŞ ALARM (model buldu, doğru cevapta yok)", yanlis),
                          ("KAÇIRILAN (doğru cevapta var, model bulmadı)", kacan)):
        print(f"\n=== {baslik}: {len(liste)} ===")
        for y, diger, cumle, onceki, kimlik in liste[:adet]:
            diger_s = "; ".join(f"{d['tur']}:{d['metin']}" for d in diger) or "—"
            print(f"[{kimlik}] {y['tur']}: «{y['metin']}»\n   cümle : {cumle}\n   önceki: …{onceki}\n"
                  f"   {'doğru cevapta' if 'ALARM' in baslik else 'model'}: {diger_s}")


def kufur_oy(et: list[str], bas: int, bit: int) -> list[str]:
    """bas..bit'i KÜFÜR yapar; içine düştüğü başka türden öbek (ör. ŞİKAYET) sol ve sağ parça olarak kalır
    (etiket kuralı: "şikâyetin içindeki hakaret kelimesi KÜFÜR, geri kalanı ŞİKAYET"). backend listeler.kufur_oy ile aynı."""
    from bilou import bilou_to_spans

    spanlar = []
    for s in bilou_to_spans(["x"] * len(et), et):
        if s["bit"] < bas or s["bas"] > bit:
            spanlar.append((s["bas"], s["bit"], s["tur"]))
            continue
        if s["bas"] < bas:
            spanlar.append((s["bas"], bas - 1, s["tur"]))
        if s["bit"] > bit:
            spanlar.append((bit + 1, s["bit"], s["tur"]))
    spanlar.append((bas, bit, "KUFUR"))
    yeni = ["O"] * len(et)
    for b, e, t in spanlar:
        yeni[b:e + 1] = [f"U-{t}"] if b == e else [f"B-{t}"] + [f"I-{t}"] * (e - b - 1) + [f"L-{t}"]
    return yeni


def sozluk_uygula(kelimeler: list[str], etiketler: list[str], oy: bool = False) -> list[str]:
    """Çalışan sistemdeki küfür listesi: etiketsiz yere KÜFÜR ekler; oy=True ise başka türden öbeğin içindeki küfrü
    de oyar (KÜFÜR öbeğine zaten değiyorsa dokunmaz)."""
    from kufur_sozluk import kufur_bul

    et = list(etiketler)
    for bas, bit in kufur_bul(kelimeler):
        aralik = et[bas:bit + 1]
        if all(e == "O" for e in aralik):
            et[bas:bit + 1] = ["U-KUFUR"] if bas == bit else ["B-KUFUR"] + ["I-KUFUR"] * (bit - bas - 1) + ["L-KUFUR"]
        elif oy and not any(e.endswith("-KUFUR") for e in aralik):
            et = kufur_oy(et, bas, bit)
    return et


def liste_katmani(esnek: bool, tokenizer: Path):
    """Çalışan sistemdeki KÜFÜR kelime listesinin kurulumdaki hâli (göç 0002 + 0004 + 0005; arayüzden eklenenler
    yok). esnek: bir harf farkla eşleşme (canlı ayar kufur_esnek; olağan kelimeler ilk modelin sözlüğünden)."""
    import importlib.util

    sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))
    from flagapi.listeler import Katman, ifade_normal, normal_kelimeler

    surumler = Path(__file__).parents[1] / "backend" / "flagapi" / "goc" / "versions"

    def goc(ad: str):
        sp = importlib.util.spec_from_file_location(ad, next(surumler.glob(f"{ad}_*.py")))
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        return m

    g2, g4, g5 = goc("0002"), goc("0004"), goc("0005")
    ara = [y for y in g2.YAZILIS if ifade_normal(y) != "defol"] + g5.ARA
    haric = g4.YAZILIS + g5.HARIC
    k = Katman(ara={"KUFUR": [tuple(ifade_normal(y).split()) for y in ara]},
               haric={"KUFUR": [tuple(ifade_normal(y).split()) for y in haric]})
    if esnek:
        k.normal = normal_kelimeler(str(tokenizer))
        k.esnek = {"KUFUR"}
        if not k.normal:
            sys.exit(f"esnek eşleşme için sözlük yok: {tokenizer}")
    return k


def esnek_ornekleri_yaz(satirlar: list[dict], once: list[list[str]], sonra: list[list[str]], adet: int) -> None:
    """Esnek eşleşmenin eklediği kelimeler: altın etiketi KÜFÜR olanlar (kazanç) ve olmayanlar (yanlış alarm)."""
    from collections import Counter

    dogru, yanlis = Counter(), Counter()
    for s, e1, e2 in zip(satirlar, once, sonra):
        for i, (a, b) in enumerate(zip(e1, e2)):
            if a == "O" and b.endswith("-KUFUR"):
                (dogru if s["etiketler"][i].endswith("-KUFUR") else yanlis)[s["tokenler"][i].lower()] += 1
    print(f"\nesnek eşleşmenin eklediği kelimeler: altını KÜFÜR {sum(dogru.values())}, değil {sum(yanlis.values())}")
    print("  KÜFÜR (kazanç):", ", ".join(f"{w} ×{n}" for w, n in dogru.most_common(adet)) or "—")
    print("  KÜFÜR değil (yanlış alarm):", ", ".join(f"{w} ×{n}" for w, n in yanlis.most_common(adet)) or "—")


def main() -> None:
    from tahmin import model_ac

    ap = argparse.ArgumentParser()
    ap.add_argument("modeller", nargs="+")
    ap.add_argument("--veri", nargs="+", required=True)
    ap.add_argument("--onnx", default="model-int8.onnx", help="boş bırakmak için --onnx ''")
    ap.add_argument("--esiksiz", action="store_true", help="esikler.json'u yok say (eşiksiz karşılaştır)")
    ap.add_argument("--olumsuzluk-filtresi", nargs="?", const="hepsi", choices=["hepsi", "ikisi"],
                    help="model çıktısına olumsuzluk filtresi (src/olumsuzluk.py) uygula; 'ikisi': her model filtresiz ve "
                         "filtreli iki sütun olarak")
    ap.add_argument("--kufur-sozluk", nargs="?", const="hepsi", choices=["hepsi", "ikisi", "uc"],
                    help="çalışan sistemdeki küfür sözlüğünü (src/kufur_sozluk.py; modelin etiketsiz bıraktığı yerde "
                         "KÜFÜR ekler) uygula; 'ikisi': sözlüksüz ve sözlüklü iki sütun. Not: test verisinin KÜFÜR "
                         "etiketleri kısmen aynı sözlükle tamamlandı (kufur_tamamla), sözlüğün kazancı biraz şişkin çıkar. 'uc': "
                         "sözlüksüz, sözlüklü ve sözlüklü+oyma (ŞİKAYET öbeği içindeki küfrü de KÜFÜR yapar)")
    ap.add_argument("--kufur-liste", choices=["tam", "esnek", "ikisi"],
                    help="çalışan sistemdeki KÜFÜR kelime listesini (göçlerdeki kurulum hâli) model + filtre sonrası "
                         "uygula: tam = olduğu gibi, esnek = bir harf farkla da (canlı ayar kufur_esnek), ikisi = "
                         "listesiz + tam + esnek sütunları. --kufur-sozluk yerine geçer")
    ap.add_argument("--esnek-ornek", type=int, default=20, help="esnek eşleşmenin eklediği en sık kaç kelime yazılsın")
    ap.add_argument("--id-haric", help="kimliği bu düzenli ifadeye uyan cümleleri çıkar (ör. '^yodas_': altın "
                                       "etiketi gürültülü YouTube parçaları)")
    ap.add_argument("--baglam-veri", nargs="*",
                    help="bağlamlı modeller için önceki sıraların aranacağı dosyalar (varsayılan: --veri). Gürültülü "
                         "test dosyasında temsilci sıraları yok: asıl diyalog dosyalarını ver.")
    ap.add_argument("--hepsi", action="store_true",
                    help="bolum.json'a bakma, verideki bütün müşteri cümlelerini test et (eğitimde HİÇ kullanılmamış "
                         "yeni bir test dosyası için, ör. diyaloglar_test2)")
    ap.add_argument("--hatalar", type=int, default=0,
                    help="ilk modelin bu kadar yanlış alarm ve kaçırılan örneğini (bağlamıyla) yaz")
    a = ap.parse_args()

    bolum = json.loads((Path(a.modeller[0].split("+")[0]) / "bolum.json").read_text(encoding="utf-8"))
    tum = [s for y in a.veri for s in oku(y)]
    kaynak = [s for y in a.baglam_veri for s in oku(y)] if a.baglam_veri else tum
    baglam_ekle(tum, 30, kaynak=kaynak)  # her model kendi bağlam uzunluğunu keser; bağlamsız model kullanmaz
    satirlar = [s for s in tum if (a.hepsi or bolum.get(diyalog_id(s["id"])) == "test")
                and s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    satirlar = [x for x in (satiri_cevir(s) for s in satirlar) if x["tokenler"]]
    if a.id_haric:
        import re

        once = len(satirlar)
        satirlar = [x for x in satirlar if not re.search(a.id_haric, x["id"])]
        print(f"--id-haric {a.id_haric!r}: {once - len(satirlar)} cümle çıkarıldı")
    if not satirlar:
        sys.exit("test cümlesi yok (bolum.json bu veriyle mi üretildi?)")
    for m in [x for y in (a.modeller if a.hepsi else a.modeller[1:]) for x in y.split("+")]:
        b = Path(m) / "bolum.json"
        if b.exists():
            diger = json.loads(b.read_text(encoding="utf-8"))
            sizan = sum(diger.get(diyalog_id(s["id"])) == "egitim" for s in satirlar)
            if sizan:
                print(f"UYARI: {m} bu test cümlelerinin {sizan} tanesini eğitimde görmüş; karşılaştırma ona avantajlı.")

    from olumsuzluk import filtrele

    filtre_ler = {None: (False,), "hepsi": (True,), "ikisi": (False, True)}[a.olumsuzluk_filtresi]
    sozluk_ler = {None: (False,), "hepsi": (True,), "ikisi": (False, True), "uc": (False, True, "oy")}[a.kufur_sozluk]
    if a.kufur_liste:
        sozluk_ler = {"tam": ("liste",), "esnek": ("esnek",), "ikisi": (False, "liste", "esnek")}[a.kufur_liste]
    sutunlar = [(m, f, z) for m in a.modeller for f in filtre_ler for z in sozluk_ler]
    katmanlar = {z: liste_katmani(z == "esnek", Path(a.modeller[0].split("+")[0]) / "tokenizer.json")
                 for z in sozluk_ler if z in ("liste", "esnek")}
    ara_tahmin = {}
    sonuc = {}
    tahminler = {}
    for m in a.modeller:
        model = model_ac(m, onnx=a.onnx or None, **({"esikler": {}} if a.esiksiz else {}))
        t0 = time.perf_counter()
        tahmin = []
        for i in range(0, len(satirlar), 32):
            parca = satirlar[i: i + 32]
            tahmin += model.etiketle([s["tokenler"] for s in parca], baglamlar=[s["baglam"] for s in parca])
        ms = 1000 * (time.perf_counter() - t0) / len(satirlar)
        tahminler[m] = (tahmin, ms)
        if a.hatalar and m == a.modeller[0]:
            hatalari_yaz(satirlar, tahmin, a.hatalar)
    for m, filtreli, sozluklu in sutunlar:
        tahmin, ms = tahminler[m]
        if filtreli:
            tahmin = [filtrele(s["tokenler"], et)[0] for s, et in zip(satirlar, tahmin)]
        if sozluklu in katmanlar:
            tahmin = [katmanlar[sozluklu].uygula(s["tokenler"], et)[0] for s, et in zip(satirlar, tahmin)]
            ara_tahmin[(m, filtreli, sozluklu)] = tahmin
        elif sozluklu:
            tahmin = [sozluk_uygula(s["tokenler"], et, oy=sozluklu == "oy") for s, et in zip(satirlar, tahmin)]
        sonuc[(m, filtreli, sozluklu)] = {**skorla(satirlar, tahmin), "ms": ms}

    adlar = ["+".join(Path(x).name for x in m.split("+")) + ("*" if (Path(m.split("+")[0]) / (
        "toplu_esikler.json" if "+" in m else "esikler.json")).exists() and not a.esiksiz else "")
        + (" +olumsuz" if f else "") + {"oy": " +sözlük+oy", "liste": " +liste", "esnek": " +liste esnek"}.get(z, " +sözlük" if z else "")
        for m, f, z in sutunlar]
    gen = max(len(x) for x in adlar) + 3
    print(f"\n{len(satirlar)} test cümlesi (müşteri, STT biçimi, {a.onnx or 'pytorch'}); örnek sayısı: "
          + ", ".join(f"{t} {sonuc[sutunlar[0]]['gercek'][t]}" for t in TURLER))
    def satir(ad: str, degerler: list[str]) -> None:  # Python 3.11 uyumlu (f-string içinde aynı tırnak yok)
        print(ad.ljust(24) + "".join(d.rjust(gen) for d in degerler))

    satir("", adlar)
    for tur in TURLER:
        satir("esnek F1 " + tur, ["—" if sonuc[m]["f1"][tur] is None else "%.2f" % sonuc[m]["f1"][tur]
                                  for m in sutunlar])
    satir("cümle düzeyi doğru", ["%%%.0f" % (100 * sonuc[m]["cumle"]) for m in sutunlar])
    satir("yanlış alarm", [str(sonuc[m]["yanlis"]) for m in sutunlar])
    satir("kaçırılan", [str(sonuc[m]["kacan"]) for m in sutunlar])
    satir("ms / cümle (CPU)", ["%.1f" % sonuc[m]["ms"] for m in sutunlar])
    for m, f, z in sutunlar:
        if z == "esnek" and (m, f, "liste") in ara_tahmin:
            esnek_ornekleri_yaz(satirlar, ara_tahmin[(m, f, "liste")], ara_tahmin[(m, f, z)], a.esnek_ornek)
    if any(x.endswith("*") for x in adlar):
        print("* tür eşikleriyle (esikler.json / toplu_esikler.json); eşiksiz görmek için --esiksiz")

if __name__ == "__main__":
    sys.exit(main())
