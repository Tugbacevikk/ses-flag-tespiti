"""Güven ölçümü (kalibrasyon): model bir flag'e "%90 eminim" dediğinde o flag'lerin gerçekten ~%90'ı doğru mu?

Arayüzdeki güven yüzdesi = flag'in kelimelerinde o türün olasılığının ortalaması (backend/flagapi/flag.py ile aynı
hesap). Bu araç güveni aralıklara (kutulara) böler ve her kutuda gerçek doğruluk oranını verir.

İki kaynak:
  1. Etiketli veri (varsayılan): modelin bolum.json'undaki DOĞRULAMA cümleleri (test3 kullanılmaz).
         python src/guven_olc.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g
     Ayrı bir etiketli dosyanın tamamı için: --veri data/bilou/test2_altin.jsonl --hepsi
     Doğru = aynı türde, en az bir kelimesi örtüşen gerçek flag var (esnek ölçü, karsilastir.py ile aynı).
  2. Gerçek çağrılar: arayüzde ✓ / ✗ / Tür kararı verilmiş MODEL flag'leri (liste, sözlük, anlam ve elle
     eklenenler hariç). Kaydedilmiş güven ile insan kararı karşılaştırılır; model gerekmez.
         python src/guven_olc.py --db
     Doğru = ✓; yanlış = ✗ ya da tür değiştirildi.

Çıktı yalnız sayıdır (cümle/çağrı metni yazılmaz). Okuma:
  - "fark" = gerçek doğruluk − ortalama güven. Eksi: model fazla emin; artı: model çekingen.
  - ECE (beklenen kalibrasyon hatası): kutu farklarının flag sayısıyla ağırlıklı ortalaması; 0'a yakın = iyi.
  - "güven < X olanlar" satırları, Flag Arama → İncelenecekler için hangi güvenin altının insana gösterilmesi
    gerektiğini seçmeye yarar.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
sys.path.insert(0, str(KOK / "backend"))

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
KUTULAR = (0.0, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0001)
ESIKLER = (0.6, 0.7, 0.8, 0.9)


# ---------------------------------------------------------------- saf hesaplar (testli)

def span_guvenleri(etiketler: list[str], olas, id2etiket: dict) -> list[dict]:
    """Bir cümlenin tahmin etiketleri + kelime olasılıkları (kelime × etiket) → [{tur, bas, bit, guven}].
    Güven: öbek kelimelerinde o türün (B/I/L/U toplamı) olasılığının ortalaması."""
    from bilou import bilou_to_spans

    tur_no: dict[str, list[int]] = {}
    for i, e in id2etiket.items():
        tur_no.setdefault(e.split("-", 1)[-1], []).append(int(i))
    out = []
    for sp in bilou_to_spans([""] * len(etiketler), etiketler):
        g = [float(olas[j, tur_no[sp["tur"]]].sum()) for j in range(sp["bas"], sp["bit"] + 1)]
        out.append({"tur": sp["tur"], "bas": sp["bas"], "bit": sp["bit"], "guven": sum(g) / len(g)})
    return out


def dogru_mu(span: dict, gercek: list[dict]) -> bool:
    return any(g["tur"] == span["tur"] and g["bas"] <= span["bit"] and g["bit"] >= span["bas"] for g in gercek)


def kalibrasyon(ornekler: list[tuple[float, bool]], kutular=KUTULAR) -> dict:
    """[(güven, doğru mu)] → kutular, ECE, eşik altı/üstü doğruluk."""
    satir = []
    for a, b in zip(kutular, kutular[1:]):
        k = [(g, d) for g, d in ornekler if a <= g < b]
        if k:
            ort = sum(g for g, _ in k) / len(k)
            dog = sum(d for _, d in k) / len(k)
            satir.append({"aralik": (a, min(b, 1.0)), "adet": len(k), "guven": ort, "dogruluk": dog,
                          "fark": dog - ort})
    n = len(ornekler)
    ece = sum(s["adet"] * abs(s["fark"]) for s in satir) / n if n else 0.0
    esik = []
    for e in ESIKLER:
        alt = [d for g, d in ornekler if g < e]
        ust = [d for g, d in ornekler if g >= e]
        esik.append({"esik": e, "alt_adet": len(alt), "alt_dogruluk": sum(alt) / len(alt) if alt else None,
                     "ust_adet": len(ust), "ust_dogruluk": sum(ust) / len(ust) if ust else None})
    return {"adet": n, "dogruluk": sum(d for _, d in ornekler) / n if n else None,
            "guven": sum(g for g, _ in ornekler) / n if n else None, "ece": ece, "kutular": satir, "esikler": esik}


def rapor(baslik: str, hepsi: list[tuple[str, float, bool]]) -> str:
    """hepsi: [(tür, güven, doğru mu)]"""
    yuzde = lambda x: "—" if x is None else f"%{100 * x:.0f}"  # noqa: E731
    k = kalibrasyon([(g, d) for _, g, d in hepsi])
    m = [f"## {baslik}", "", f"{k['adet']} flag · ortalama güven {yuzde(k['guven'])} · gerçek doğruluk "
         f"{yuzde(k['dogruluk'])} · ECE {k['ece']:.3f}", "",
         "| Güven aralığı | Flag | Ortalama güven | Gerçek doğruluk | Fark |", "|---|---|---|---|---|"]
    for s in k["kutular"]:
        a, b = s["aralik"]
        m.append(f"| %{100 * a:.0f}–%{100 * b:.0f} | {s['adet']} | {yuzde(s['guven'])} | {yuzde(s['dogruluk'])} | "
                 f"{100 * s['fark']:+.0f} puan |")
    m += ["", "| Eşik | Altında: flag / doğruluk | Üstünde: flag / doğruluk |", "|---|---|---|"]
    for e in k["esikler"]:
        m.append(f"| %{100 * e['esik']:.0f} | {e['alt_adet']} / {yuzde(e['alt_dogruluk'])} | "
                 f"{e['ust_adet']} / {yuzde(e['ust_dogruluk'])} |")
    m += ["", "| Tür | Flag | Ortalama güven | Gerçek doğruluk | ECE |", "|---|---|---|---|---|"]
    for t in TURLER:
        x = [(g, d) for tur, g, d in hepsi if tur == t]
        if x:
            kt = kalibrasyon(x)
            m.append(f"| {t} | {kt['adet']} | {yuzde(kt['guven'])} | {yuzde(kt['dogruluk'])} | {kt['ece']:.3f} |")
    return "\n".join(m) + "\n"


# ---------------------------------------------------------------- kaynaklar

def veriden(model_adi: str, veri: list[str] | None, hepsi: bool) -> list[tuple[str, float, bool]]:
    from bilou import bilou_to_spans
    from tahmin import model_ac

    if hepsi:
        from firma_guncelle import test_satirlari

        if not veri:
            sys.exit("--hepsi için --veri gerekli")
        satirlar = test_satirlari(veri)
    else:
        from gliner_dene import dogrulama_cumleleri

        satirlar = dogrulama_cumleleri(model_adi, veri, 0)
    model = model_ac(model_adi, onnx="model-int8.onnx")
    id2 = model.modeller[0].id2etiket if hasattr(model, "modeller") else model.id2etiket
    out = []
    for i in range(0, len(satirlar), 32):
        p = satirlar[i: i + 32]
        cumle = [s["tokenler"] for s in p]
        q = model.kelime_olasiliklari(cumle, [s.get("baglam", []) for s in p])
        for s, et, o in zip(p, model.coz(cumle, q), q):
            gercek = bilou_to_spans(s["tokenler"], s["etiketler"])
            out += [(x["tur"], x["guven"], dogru_mu(x, gercek)) for x in span_guvenleri(et, o, id2)]
    return out


def db_den(db_url: str | None) -> list[tuple[str, float, bool]]:
    from sqlalchemy import select

    from flagapi.ayarlar import Ayarlar
    from flagapi.db import Flag, Inceleme, baglan

    _, Oturum = baglan(db_url or Ayarlar().db_url)
    out = []
    with Oturum() as s:
        son: dict[int, str] = {}
        for i in s.scalars(select(Inceleme).where(Inceleme.flag_id.is_not(None))
                           .where(Inceleme.karar.in_(["dogru", "yanlis", "tur_degisti"]))
                           .order_by(Inceleme.zaman, Inceleme.id)).all():
            son[i.flag_id] = i.karar  # aynı flag'e birden çok karar: sonuncusu
        for f in s.scalars(select(Flag).where(Flag.id.in_(list(son)))).all():
            if f.guven is None or f.model_surumu in ("liste", "sozluk", "anlam", "elle"):
                continue
            out.append((f.tur, float(f.guven), son[f.id] == "dogru"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?", help="flag modeli: klasör ya da klasör1+klasör2 (--db ile gerekmez)")
    ap.add_argument("--veri", nargs="+", help="BILOU dosyaları (verilmezse modelin egitim_komutu.json'undan)")
    ap.add_argument("--hepsi", action="store_true", help="--veri dosyalarının tamamı (doğrulama payı değil)")
    ap.add_argument("--db", nargs="?", const="", default=None,
                    help="arayüzde incelenmiş gerçek çağrı flag'leri (değer verilmezse backend ayarındaki veritabanı)")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    a = ap.parse_args()

    metin = "# Güven ölçümü\n\n"
    if a.model:
        kaynak = "verinin tamamı" if a.hepsi else "doğrulama cümleleri"
        metin += rapor(f"Etiketli veri ({kaynak}) · `{a.model}`", veriden(a.model, a.veri, a.hepsi)) + "\n"
    if a.db is not None:
        x = db_den(a.db or None)
        metin += rapor("Gerçek çağrılar (arayüzde incelenmiş model flag'leri)", x) if x else \
            "## Gerçek çağrılar\n\nİncelenmiş (güveni kayıtlı) model flag'i yok.\n"
    if not a.model and a.db is None:
        sys.exit("model ya da --db verin")
    print(metin)
    if a.rapor:
        Path(a.rapor).write_text(metin, encoding="utf-8")
        print(f"rapor: {a.rapor}")


if __name__ == "__main__":
    main()
