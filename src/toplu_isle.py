"""Bir klasördeki bütün ses dosyalarını backend'e yükler, analizlerin bitmesini bekler ve sonuçları Excel'in açtığı
iki CSV dosyasına yazar. Analizler backend'in veritabanında kalır (arayüzde de görünür); CSV yalnız özet çıktıdır.

    python src/toplu_isle.py D:\\gelen_kayitlar                       (alt klasörler dahil)
    python src/toplu_isle.py D:\\gelen_kayitlar --api http://localhost:8001 --cikti sonuclar

Çıktı (varsayılan: <klasör>/flag_sonuclari/):
  cagrilar.csv : dosya, süre, analiz süresi, RTF, konuşmacı düzeni, tür başına flag sayısı, durum/hata
  flagler.csv  : her flag bir satır: dosya, tür, konuşmacı, saniye, flag'li söz
Aynı dosya daha önce aynı STT ile işlendiyse yeniden analiz edilmez, var olan sonuç yazılır.
API_ANAHTARI ortam değişkeni varsa istekler onunla yapılır.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

UZANTILAR = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".amr", ".webm", ".wma", ".3gp", ".mp4"}
TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")


def dosyalari_bul(klasor: Path) -> list[Path]:
    return sorted(p for p in klasor.rglob("*") if p.is_file() and p.suffix.lower() in UZANTILAR
                  and "flag_sonuclari" not in p.parts)


def analiz_suresi(sureler: dict | None) -> float | None:
    """İşin kaydettiği aşama sürelerinden toplam (yoksa None). 'toplam_sn' varsa o kullanılır."""
    if not sureler:
        return None
    if "toplam_sn" in sureler:
        return float(sureler["toplam_sn"])
    return None


def cagri_satiri(yol: Path, kok: Path, c: dict) -> dict:
    is_ = c.get("is") or {}
    analiz = analiz_suresi(is_.get("sureler"))
    sure = c.get("sure") or 0
    satir = {"dosya": str(yol.relative_to(kok)), "sure_sn": round(sure, 1),
             "analiz_sn": None if analiz is None else round(analiz, 1),
             "rtf": None if (analiz is None or not sure) else round(analiz / sure, 3),
             "kanal": {1: "mono", 2: "stereo"}.get(c.get("kanal_sayisi"), c.get("kanal_sayisi")),
             "durum": c.get("durum"), "hata": c.get("hata") or is_.get("hata") or ""}
    sayilar = c.get("flag_sayilari") or {}
    for t in TURLER:
        satir[t] = sayilar.get(t, 0)
    return satir


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("klasor", type=Path)
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--cikti", type=Path, help="CSV klasörü (varsayılan: <klasör>/flag_sonuclari)")
    ap.add_argument("--bekle", type=int, default=3600, help="bir çağrı için en çok bekleme (sn)")
    ap.add_argument("--oncelik", choices=["normal", "yuksek"], default="normal",
                    help="yuksek: bu klasörün kayıtları kuyrukta bekleyenlerin önüne geçer")
    a = ap.parse_args()

    dosyalar = dosyalari_bul(a.klasor)
    if not dosyalar:
        sys.exit(f"{a.klasor} içinde ses dosyası yok ({', '.join(sorted(UZANTILAR))})")
    cikti = a.cikti or a.klasor / "flag_sonuclari"
    cikti.mkdir(parents=True, exist_ok=True)
    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=a.api, timeout=300, headers=basliklar)
    try:
        c.get("/api/saglik").raise_for_status()
    except httpx.HTTPError as e:
        sys.exit(f"backend'e ulaşılamadı ({a.api}): {e}")

    # 1) hepsini yükle (kuyruğa girer; backend sırayla işler)
    yuklenen: list[tuple[Path, str]] = []
    for i, yol in enumerate(dosyalar, 1):
        try:
            for _ in range(20):  # 429: backend'in istek sınırı (YUKLEME_SINIRI) — bekleyip yeniden dene
                with yol.open("rb") as f:
                    r = c.post("/api/calls", files={"dosya": (yol.name, f, "application/octet-stream")},
                               data={"ek_bilgi": json.dumps({"kaynak_yol": yol.relative_to(a.klasor).as_posix()}),
                                     "oncelik": a.oncelik})
                if r.status_code != 429:
                    break
                time.sleep(float(r.headers.get("Retry-After", "5")))
            r.raise_for_status()
            d = r.json()
            yuklenen.append((yol, d["cagri_id"]))
            print(f"[{i}/{len(dosyalar)}] yüklendi{' (daha önce işlenmiş)' if d.get('tekrar') else ''}: {yol.name}")
        except (httpx.HTTPError, OSError) as e:
            print(f"[{i}/{len(dosyalar)}] YÜKLENEMEDİ: {yol.name}: {e}")

    # 2) bitmelerini bekle, sonuçları topla
    cagri_satirlari, flag_satirlari = [], []
    for i, (yol, cid) in enumerate(yuklenen, 1):
        bas = time.monotonic()
        while True:
            d = c.get(f"/api/calls/{cid}").json()
            if d["durum"] in ("bitti", "hata") or time.monotonic() - bas > a.bekle:
                break
            time.sleep(2)
        satir = cagri_satiri(yol, a.klasor, d)
        cagri_satirlari.append(satir)
        if d["durum"] == "bitti":
            for f in c.get(f"/api/calls/{cid}/flags").json():
                flag_satirlari.append({"dosya": satir["dosya"], "tur": f["tur"], "konusmaci": f.get("konusmaci"),
                                       "saniye": None if f.get("bas") is None else round(f["bas"], 1),
                                       "soz": f.get("metin", "")})
        ozet = " ".join(f"{t}:{satir[t]}" for t in TURLER if satir[t])
        rtf = f" · RTF {satir['rtf']}" if satir["rtf"] else ""
        print(f"[{i}/{len(yuklenen)}] {satir['durum']}: {yol.name} · {satir['sure_sn']} sn{rtf} · {ozet or 'flag yok'}")

    # 3) Excel'in Türkçe karakterleri doğru açması için utf-8-sig, ayraç ;
    for ad, satirlar in (("cagrilar.csv", cagri_satirlari), ("flagler.csv", flag_satirlari)):
        if not satirlar:
            continue
        with (cikti / ad).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(satirlar[0]), delimiter=";")
            w.writeheader()
            w.writerows(satirlar)
    bitti = sum(s["durum"] == "bitti" for s in cagri_satirlari)
    print(f"\n{bitti}/{len(dosyalar)} çağrı analiz edildi · {len(flag_satirlari)} flag · çıktı: {cikti}")
    for t in TURLER:
        n = sum(1 for s in cagri_satirlari if s[t])
        print(f"  {t:<8} içeren çağrı: {n}")


if __name__ == "__main__":
    main()
