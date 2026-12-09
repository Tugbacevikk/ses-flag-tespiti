"""Konuşmacı ayırma ayarlarını GERÇEK kayıtlarda ölçer. Doğru cevap: arayüzde konuşmacısı elle düzeltilmiş çağrılar.

Önce arayüzde 2-3 çağrıyı baştan sona gözden geçir: rolü yanlış her satırın konuşmacısını açılır listeden düzelt
(doğru satırlara dokunma; dokunulmayan satır doğru sayılır). Sonra (backend açıkken):

    python src/konusmaci_olc.py                    # konuşmacısı elle düzeltilmiş bütün çağrılar
    python src/konusmaci_olc.py --cagri <id> <id>  # belirli çağrılar

Her ayar için: sesi yeniden ayırır, düzeltilmiş transkriptin kelimelerini (zamanlarıyla) yeni bölütlere dağıtır,
rolleri aynı kuralla (rolleri_ata) bulur ve kelime düzeyinde doğru rol oranını yazar. STT yeniden çalışmaz.
Ayrıca backend/.env ayarlarıyla aynı yerden model yollarını okur (DIARIZASYON_SEGMENT, DIARIZASYON_GOMME).

Yapay mono çağrılarla (ses_uret.py --mono; doğru cevap .json'daki sıra zamanları, elle düzeltme gerekmez):

    python src/konusmaci_olc.py --dogru-klasor data/ses_mono

Klasördeki her .wav backend'e yüklenir (daha önce yüklendiyse aynı çağrı kullanılır); her kelimenin doğru rolü,
ortası hangi doğru sıranın zaman aralığına düşüyorsa onun konuşmacısıdır. Backend'in şu anki sonucu da ölçülür.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flagapi.ayarlar import Ayarlar  # noqa: E402
from flagapi.konusmaci import KonusmaciAyirici, metinle_birlestir, rolleri_ata, rolleri_karar  # noqa: E402
from flagapi.ses import SR, oku  # noqa: E402

AYARLAR = [  # (ad, kişi sayısı, eşik, yumuşatma sn, en az iki)
    ("eski: eşik 0.3", 0, 0.3, 0.0, False),
    ("eşik 0.3 + yumuşatma", 0, 0.3, 1.0, True),
    ("eşik 0.4 + yumuşatma", 0, 0.4, 1.0, True),
    ("eşik 0.5 + yumuşatma", 0, 0.5, 1.0, True),
    ("tam 2 kişi + yumuşatma", 2, 0.0, 1.0, False),
    ("tam 3 kişi + yumuşatma", 3, 0.0, 1.0, False),
]
ROLLER = ("MUSTERI", "TEMSILCI")


def zamandan_roller(kelimeler: list[dict], siralar: list[dict], pay: float = 0.25) -> list[str | None]:
    """Doğru cevabın sıra zamanlarına göre her kelimenin rolü (ortası hiçbir sıraya düşmeyen: None)."""
    roller = []
    for k in kelimeler:
        orta = (k["bas"] + k["bit"]) / 2
        en = None
        for s in siralar:
            if s["bas"] - pay <= orta <= s["bit"] + pay:
                if en is None or abs((s["bas"] + s["bit"]) / 2 - orta) < abs((en["bas"] + en["bit"]) / 2 - orta):
                    en = s
        roller.append(en["konusmaci"] if en and en["konusmaci"] in ROLLER else None)
    return roller


def klasor_cagrilari(c, klasor: Path) -> list[tuple[str, dict]]:
    """Klasördeki .wav'ları yükler (tekrar yükleme aynı çağrıyı döner), bitmesini bekler: [(çağrı id, doğru json)]."""
    cikti = []
    for wav in sorted(klasor.glob("*.wav")):
        js = wav.with_suffix(".json")
        if not js.exists():
            continue
        r = c.post("/api/calls", files={"dosya": (wav.name, wav.read_bytes(), "application/octet-stream")}).json()
        for _ in range(1200):
            d = c.get(f"/api/jobs/{r['is_id']}").json() if r.get("is_id") else {"durum": "bitti"}
            if d["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.5)
        if d["durum"] == "bitti":
            cikti.append((r["cagri_id"], json.loads(js.read_text(encoding="utf-8"))))
        else:
            print(f"{wav.name}: analiz hatası {d.get('hata')}")
    return cikti


def tahmin_rolleri(bolutler, kelimeler: list[dict], model=None, esik: float = 0.8) -> list[str | None]:
    """Her kelimeyi ortası hangi (ham) bölütteyse ona ver; bölüt metinlerinden rol bul (kalıp + küme, varsa rol
    modeli: backend'deki gibi); kelime başına rol döndür."""
    ait: list[int | None] = []
    for k in kelimeler:
        orta = (k["bas"] + k["bit"]) / 2
        en = None
        for i, b in enumerate(bolutler):
            if b.bas - 0.25 <= orta <= b.bit + 0.25:
                en = i
                break
        ait.append(en)
    siralar = []
    for i, b in enumerate(bolutler):
        metin = " ".join(k["metin"] for k, a in zip(kelimeler, ait) if a == i)
        if metin:
            siralar.append({"konusmaci_no": b.konusmaci, "bas": b.bas, "metin": metin, "_i": i})
    roller = dict(zip((s["_i"] for s in siralar), rolleri_karar(siralar, rolleri_ata(siralar), model, esik)))
    return [roller.get(a) if a is not None else None for a in ait]


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--cagri", nargs="*", help="çağrı kimlikleri (verilmezse konuşmacısı elle düzeltilmiş hepsi)")
    ap.add_argument("--rol-modeli", default=str(Path(__file__).resolve().parents[1] / "modeller" / "rol-modeli"),
                    help="varsa her ayar bir de rol modeliyle ölçülür")
    ap.add_argument("--metin-modeli", default=str(Path(__file__).resolve().parents[1] / "modeller" / "konusmaci-metin"),
                    help="varsa rol modelli ayarlar bir de metinden konuşmacı modeliyle (kelime düzeyi) ölçülür")
    ap.add_argument("--dogru-klasor", help="ses_uret.py --mono çıktısı: doğru rol .json'daki sıra zamanlarından")
    a = ap.parse_args()
    ayar = Ayarlar()
    if not (ayar.diarizasyon_segment and ayar.diarizasyon_gomme):
        sys.exit("backend/.env içinde DIARIZASYON_SEGMENT ve DIARIZASYON_GOMME tanımlı değil")
    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=a.api, timeout=300, headers=basliklar)

    dogrular: dict[str, dict] = {}
    kimlikler = a.cagri
    if a.dogru_klasor:
        dogrular = dict(klasor_cagrilari(c, Path(a.dogru_klasor)))
        kimlikler = list(dogrular)
    elif not kimlikler:
        kimlikler = []
        sayfa = 1
        while True:
            r = c.get("/api/calls", params={"durum": "bitti", "sayfa": sayfa, "boyut": 200}).json()
            for x in r["cagrilar"]:
                tr = c.get(f"/api/calls/{x['id']}/transcript").json()
                if any(d["karar"] in ("konusmaci", "bolme", "birlesme") for d in tr.get("duzeltmeler", [])):
                    kimlikler.append(x["id"])
            if sayfa * 200 >= r["toplam"]:
                break
            sayfa += 1
    if not kimlikler:
        sys.exit("konuşmacısı elle düzeltilmiş çağrı yok. Arayüzde 2-3 çağrının yanlış konuşmacılarını düzelt.")

    ayiricilar = {ad: KonusmaciAyirici(ayar.diarizasyon_segment, ayar.diarizasyon_gomme, ayar.stt_is_parcacigi,
                                       kisi, esik or 0.3, yum, iki)
                  for ad, kisi, esik, yum, iki in AYARLAR}
    rol = None
    if Path(a.rol_modeli, "config.json").exists():
        from rol_modeli import RolModeli

        rol = RolModeli(a.rol_modeli)
    metin = None
    if Path(a.metin_modeli, "config.json").exists():
        from konusmaci_metin import KonusmaciMetinModeli

        metin = KonusmaciMetinModeli(a.metin_modeli)
    turler = [("", None, False)] + ([(" + rol modeli", rol, False)] if rol else []) + \
        ([(" + rol + metin modeli", rol, True)] if metin else [])
    toplam = {ad + ek: [0, 0] for ad in ayiricilar for ek, _, _ in turler}  # doğru, sayılan
    if dogrular:
        toplam["sistem (şu anki backend sonucu)"] = [0, 0]
    sure = {ad: 0.0 for ad in ayiricilar}
    if not (rol or metin):
        print("not: modeller/rol-modeli ve modeller/konusmaci-metin yok; yalnız ses + kalıp kuralları ölçülür")
    for cid in kimlikler:
        tr = c.get(f"/api/calls/{cid}/transcript").json()
        kelimeler = [{**k, "rol": s["konusmaci"]} for s in tr["siralar"] for k in s["kelimeler"]]
        kelimeler.sort(key=lambda k: k["bas"])
        if cid in dogrular:  # doğru rol zamandan; backend'in verdiği rol "sistem" satırında ölçülür
            for k, r in zip(kelimeler, zamandan_roller(kelimeler, dogrular[cid]["siralar"])):
                k["sistem_rol"], k["rol"] = k["rol"], r
        olculen = [i for i, k in enumerate(kelimeler) if k["rol"] in ROLLER]
        if cid in dogrular:
            d = sum(kelimeler[i]["sistem_rol"] == kelimeler[i]["rol"] for i in olculen)
            toplam["sistem (şu anki backend sonucu)"][0] += d
            toplam["sistem (şu anki backend sonucu)"][1] += len(olculen)
        duzeltme = sum(d["karar"] in ("konusmaci", "bolme", "birlesme") for d in tr.get("duzeltmeler", []))
        with tempfile.NamedTemporaryFile(suffix=".ses", delete=False) as f:
            f.write(c.get(f"/api/calls/{cid}/audio").content)
        try:
            ses = oku(f.name).mean(axis=0)
        finally:
            os.unlink(f.name)
        print(f"\n{tr.get('dosya') or cid} · {ses.shape[0] / SR:.0f} sn · {len(olculen)} kelime "
              f"(müşteri/temsilci) · {duzeltme} elle düzeltilmiş sıra")
        olasilik = metin.olasiliklar([k["metin"] for k in kelimeler]) if metin else None
        for ad, ayirici in ayiricilar.items():
            t0 = time.perf_counter()
            bolutler = ayirici.ham_ayir(ses)
            sure[ad] += time.perf_counter() - t0
            for ek, m, metinli in turler:
                roller = tahmin_rolleri(bolutler, kelimeler, m, ayar.rol_esik)
                if metinli:
                    roller = metinle_birlestir(kelimeler, [r or "BILINMIYOR" for r in roller], olasilik,
                                               ayar.konusmaci_metin_agirlik)
                dogru = sum(roller[i] == kelimeler[i]["rol"] for i in olculen)
                isim = ad + ek
                toplam[isim][0] += dogru
                toplam[isim][1] += len(olculen)
                print(f"  {isim:<44} {len({b.konusmaci for b in bolutler})} küme · "
                      f"doğru rol %{100 * dogru / max(1, len(olculen)):.0f}")
    print("\ntoplam ayırma süresi (ayar başına):")
    for ad, sn in sure.items():
        print(f"  {ad:<44} toplam {sn:.0f} sn")
    print(f"\n=== {len(kimlikler)} çağrı, kelime düzeyinde doğru rol ===")
    for ad, (d, n) in sorted(toplam.items(), key=lambda x: -x[1][0] / max(1, x[1][1])):
        print(f"  {ad:<44} %{100 * d / max(1, n):.1f}")
    print("\nEn iyi ayarı backend/.env'e yaz: DIARIZASYON_KISI (0 = eşikle), DIARIZASYON_ESIK, DIARIZASYON_YUMUSAT, "
          "DIARIZASYON_EN_AZ_IKI; sonra backend'i yeniden başlatıp çağrıları yeniden yükle.")


if __name__ == "__main__":
    main()
