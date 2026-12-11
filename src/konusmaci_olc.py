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
ortası hangi doğru sıranın zaman aralığına düşüyorsa onun konuşmacısıdır. Backend'in şu anki sonucu da ölçülür;
ayrıca (yalnız doğru cevaplı klasörde):
  DER (konuşmacı ayırma hata oranı) = (kaçırılan konuşma + yanlış alarm + karışan rol) / doğru konuşma süresi,
      10 ms karelerle, rol düzeyinde (müşteri/temsilci); stereo ve mono ayrı.
  Yanlış konuşmacıya atanmış flag: sistemin flag'i, ortasındaki doğru konuşmacıdan başkasına yazılmışsa.
Temsilci sesi tanımayı (TEMSILCI_SESLERI) aynı ayarlarla karşılaştırmak için: --temsilci-sesleri <klasör>
(her ayarın bir de "+ temsilci sesi" satırı olur; ses tanınmayan çağrıda o satır kalıp kuralına düşer).
Ses dosyası backend'de saklanmıyorsa (SES_SAKLA=hayir) klasördeki .wav doğrudan okunur; elle düzeltilmiş gerçek
çağrılar için ses gerekir: SES_SAKLA=evet.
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
AYARLAR_ADLARI = [x[0] for x in AYARLAR]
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


def der_hesapla(dogru: list[dict], sistem: list[dict], adim: float = 0.01) -> dict[str, float]:
    """Rol düzeyinde DER bileşenleri (saniye): {"konusma", "kacan", "yanlis_alarm", "karisan"}.
    dogru/sistem: [{"bas", "bit", "konusmaci"}]; yalnız MUSTERI/TEMSILCI konuşma sayılır (anons, bilinmeyen: konuşma
    değil). Üst üste konuşmada (aynı karede iki sıra) karede doğru konuşmacılardan biri tutarsa doğru sayılır."""
    import numpy as np

    son = max([x["bit"] for x in dogru + sistem] or [0.0])
    n = int(son / adim) + 2

    def kareler(siralar):
        k = {r: np.zeros(n, bool) for r in ROLLER}
        for x in siralar:
            if x["konusmaci"] in ROLLER:
                k[x["konusmaci"]][int(x["bas"] / adim): int(x["bit"] / adim) + 1] = True
        return k

    d, s = kareler(dogru), kareler(sistem)
    d_var = d["MUSTERI"] | d["TEMSILCI"]
    s_var = s["MUSTERI"] | s["TEMSILCI"]
    tutan = (d["MUSTERI"] & s["MUSTERI"]) | (d["TEMSILCI"] & s["TEMSILCI"])
    return {"konusma": d_var.sum() * adim, "kacan": (d_var & ~s_var).sum() * adim,
            "yanlis_alarm": (s_var & ~d_var).sum() * adim, "karisan": (d_var & s_var & ~tutan).sum() * adim}


def der_orani(p: dict[str, float]) -> float:
    return (p["kacan"] + p["yanlis_alarm"] + p["karisan"]) / max(1e-9, p["konusma"])


def yanlis_konusmaci_flaglari(flagler: list[dict], dogru_siralar: list[dict]) -> list[dict]:
    """Sistemin flag'lerinden, ortasındaki doğru konuşmacıdan başkasına yazılmış olanlar."""
    out = []
    for f, r in zip(flagler, zamandan_roller(flagler, dogru_siralar)):
        if r is not None and f["konusmaci"] != r:
            out.append({**f, "dogru_konusmaci": r})
    return out


def klasor_cagrilari(c, klasor: Path) -> list[tuple[str, dict]]:
    """Klasördeki .wav'ları yükler (tekrar yükleme aynı çağrıyı döner), bitmesini bekler: [(çağrı id, doğru json)].
    Doğru json'a "_wav" (yerel ses yolu) eklenir: backend sesi saklamıyorsa oradan okunur."""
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
            cikti.append((r["cagri_id"], {**json.loads(js.read_text(encoding="utf-8")), "_wav": str(wav)}))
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


def ses_tanima_rolleri(bolutler, kelimeler: list[dict], tanima, ornekler) -> list[str | None] | None:
    """Temsilci sesi tanıma ile kelime rolleri (küme → TEMSİLCİ/MÜŞTERİ); ses tanınmazsa None."""
    roller, _ = tanima.roller(tanima.kumeleri_tani(ornekler, bolutler))
    if not roller:
        return None
    out = []
    for k in kelimeler:
        orta = (k["bas"] + k["bit"]) / 2
        b = next((b for b in bolutler if b.bas - 0.25 <= orta <= b.bit + 0.25), None)
        out.append(roller.get(b.konusmaci) if b else None)
    return out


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
    ap.add_argument("--ayar", help="yalnız adında bu metin geçen ayarlar (ör. \"tam 2\": sistemdeki DIARIZASYON_KISI=2)")
    ap.add_argument("--temsilci-sesleri", help="temsilci ses örnekleri klasörü: her ayar bir de ses tanımayla ölçülür")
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
                  for ad, kisi, esik, yum, iki in AYARLAR if not a.ayar or a.ayar in ad}
    if not ayiricilar:
        sys.exit(f"--ayar '{a.ayar}' hiçbir ayara uymuyor: {AYARLAR_ADLARI}")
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
    tanima = None
    if a.temsilci_sesleri:
        from flagapi.temsilci_ses import TemsilciTanima

        tanima = TemsilciTanima.klasorden(a.temsilci_sesleri, ayar.diarizasyon_gomme, ayar.temsilci_ses_esik,
                                          ayar.stt_is_parcacigi)
        if not tanima.ornekler:
            sys.exit(f"{a.temsilci_sesleri}: okunabilen temsilci sesi yok")
        turler.append((" + temsilci sesi", "SES", False))
    taninan = {ad: 0 for ad in ayiricilar} if tanima else {}
    toplam = {ad + ek: [0, 0] for ad in ayiricilar for ek, _, _ in turler}  # doğru, sayılan
    if dogrular:
        toplam["sistem (şu anki backend sonucu)"] = [0, 0]
    sure = {ad: 0.0 for ad in ayiricilar}
    der: dict[str, dict[str, float]] = {}  # "stereo"/"mono" → bileşen toplamları
    yanlis_flag: dict[str, list] = {"stereo": [], "mono": []}
    flag_sayisi = {"stereo": 0, "mono": 0}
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
            tur = "stereo" if (c.get(f"/api/calls/{cid}").json().get("kanal_sayisi") or 1) >= 2 else "mono"
            p = der_hesapla(dogrular[cid]["siralar"], tr["siralar"])
            der.setdefault(tur, {k: 0.0 for k in p})
            for k, v in p.items():
                der[tur][k] += v
            fl = c.get(f"/api/calls/{cid}/flags").json()
            flag_sayisi[tur] += len(fl)
            yanlis_flag[tur] += [{**f, "dosya": tr.get("dosya")} for f in yanlis_konusmaci_flaglari(fl, dogrular[cid]["siralar"])]
        duzeltme = sum(d["karar"] in ("konusmaci", "bolme", "birlesme") for d in tr.get("duzeltmeler", []))
        if cid in dogrular and Path(dogrular[cid].get("_wav", "")).exists():
            ses = oku(dogrular[cid]["_wav"]).mean(axis=0)
        else:
            yanit = c.get(f"/api/calls/{cid}/audio")
            if yanit.status_code == 410:
                print(f"{tr.get('dosya') or cid}: ses saklanmıyor (SES_SAKLA=hayir) → atlandı; ölçüm için SES_SAKLA=evet")
                continue
            with tempfile.NamedTemporaryFile(suffix=".ses", delete=False) as f:
                f.write(yanit.content)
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
                if m == "SES":
                    roller = ses_tanima_rolleri(bolutler, kelimeler, tanima, ses)
                    if roller is None:  # tanınmadı: kalıp kuralı
                        roller = tahmin_rolleri(bolutler, kelimeler, None, ayar.rol_esik)
                    else:
                        taninan[ad] += 1
                else:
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
    if der:
        print("\n=== DER (rol düzeyinde, şu anki backend sonucu) ===")
        for tur, p in der.items():
            print(f"  {tur:<7} DER %{100 * der_orani(p):.1f}  (konuşma {p['konusma']:.0f} sn · kaçan %"
                  f"{100 * p['kacan'] / max(1e-9, p['konusma']):.1f} · yanlış alarm %"
                  f"{100 * p['yanlis_alarm'] / max(1e-9, p['konusma']):.1f} · karışan %"
                  f"{100 * p['karisan'] / max(1e-9, p['konusma']):.1f})")
        print("  not: kaçan/yanlış alarm kelime zamanlarından gelir (sıra sınırı = ilk/son kelime); asıl ayırma hatası 'karışan'")
        print("\n=== Yanlış konuşmacıya atanmış flag ===")
        for tur in ("stereo", "mono"):
            if flag_sayisi[tur]:
                y = yanlis_flag[tur]
                print(f"  {tur:<7} {len(y)}/{flag_sayisi[tur]} flag (%{100 * len(y) / flag_sayisi[tur]:.1f})")
                for f in y[:10]:
                    print(f"      {f['dosya']} {f['bas']:.1f} sn {f['tur']}: '{f['metin'][:50]}' → "
                          f"{f['konusmaci']} yazıldı, doğrusu {f['dogru_konusmaci']}")
    if taninan:
        print("\ntemsilci sesi tanınan çağrı (ayar başına): " + ", ".join(f"{ad}: {n}/{len(kimlikler)}" for ad, n in taninan.items()))
    print(f"\n=== {len(kimlikler)} çağrı, kelime düzeyinde doğru rol ===")
    for ad, (d, n) in sorted(toplam.items(), key=lambda x: -x[1][0] / max(1, x[1][1])):
        print(f"  {ad:<44} %{100 * d / max(1, n):.1f}")
    print("\nEn iyi ayarı backend/.env'e yaz: DIARIZASYON_KISI (0 = eşikle), DIARIZASYON_ESIK, DIARIZASYON_YUMUSAT, "
          "DIARIZASYON_EN_AZ_IKI; sonra backend'i yeniden başlatıp çağrıları yeniden yükle.")


if __name__ == "__main__":
    main()
