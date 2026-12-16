"""Yük testi: aynı anda çok sayıda çağrı yükleyip sistemin saatte kaç çağrı işlediğini ölçer.

    python src/yuk_testi.py data/ses --adet 40 --esz 8 --api http://localhost:8001

Klasördeki ses dosyaları sırayla kullanılır; her yüklemeye çok küçük bir gürültü eklenir ki backend aynı dosyayı
"daha önce işlendi" diye atlamasın. Ölçülenler: toplam süre, saatte çağrı, saatte işlenen ses saati,
çağrı başına bekleme (yükleme → sonuç) p50/p95, hata sayısı, sağlık ucundaki kuyruk durumu.
Not: thread modunda (Redis yok) kapasite ISCI_SAYISI ile, Redis modunda çalışan işçi sayısıyla sınırlıdır.

--arayuz: yük sürerken arayüzün kullandığı uçların (çağrı listesi, Flag Arama, yeniden flag'leme) cevap süresini de
ölçer (p50/p95). Darboğaz düzeltmesinin (ağır işler kuyrukta, flag aşaması ayrı akışta) asıl ölçüsü budur: ses
kuyruğu dolu olsa bile bu süreler kısa kalmalı.
"""
from __future__ import annotations

import argparse
import io
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UZANTI = {".wav", ".flac", ".ogg"}


def _degistir(yol: Path, n: int) -> bytes:
    """Dosyaya duyulmayacak kadar küçük, her yüklemede farklı gürültü ekler (özet/sha farklı olsun)."""
    import numpy as np
    import soundfile as sf

    veri, sr = sf.read(yol, dtype="float32", always_2d=True)
    rng = np.random.default_rng(n)
    veri = veri + rng.normal(0, 1e-4, veri.shape).astype("float32")
    tampon = io.BytesIO()
    sf.write(tampon, veri, sr, format="WAV")
    return tampon.getvalue()


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--adet", type=int, default=40, help="toplam yüklenecek çağrı")
    ap.add_argument("--esz", type=int, default=8, help="aynı anda yükleyen istemci")
    ap.add_argument("--arayuz", action="store_true", help="yük sırasında arayüz uçlarının cevap süresini de ölç")
    a = ap.parse_args()

    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    dosyalar = sorted(p for p in Path(a.klasor).iterdir() if p.suffix.lower() in UZANTI)
    if not dosyalar:
        sys.exit("klasörde .wav/.flac/.ogg yok")
    c = httpx.Client(base_url=a.api, timeout=600, headers=basliklar)
    print("sistem:", c.get("/api/saglik").json())
    print(f"{a.adet} çağrı hazırlanıyor ({len(dosyalar)} farklı dosyadan)...")
    yukler = [(f"yuk_{i:04d}_{dosyalar[i % len(dosyalar)].name}", _degistir(dosyalar[i % len(dosyalar)], i))
              for i in range(a.adet)]

    def bir_cagri(ad_veri):
        ad, veri = ad_veri
        t0 = time.perf_counter()
        r = c.post("/api/calls", files={"dosya": (ad, veri, "audio/wav")})
        if r.status_code != 202:
            return {"hata": f"yükleme {r.status_code}: {r.text[:120]}"}
        is_id, cagri = r.json()["is_id"], r.json()["cagri_id"]
        while True:
            d = c.get(f"/api/jobs/{is_id}").json()
            if d["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.5)
        sure = c.get(f"/api/calls/{cagri}").json().get("sure") or 0
        return {"bekleme": time.perf_counter() - t0, "ses_sn": sure, "durum": d["durum"],
                "hata": d.get("hata") if d["durum"] == "hata" else None, "sureler": d.get("sureler") or {}}

    import threading

    arayuz: dict[str, list[float]] = {"liste": [], "ara": [], "flagle": []}
    dur = threading.Event()

    def arayuz_olc():
        """Yük sürerken her 2 sn'de bir arayüzün kullandığı uçlar (gerçek kullanıcı gibi)."""
        biten = None
        while not dur.wait(2):
            for ad, istek in (("liste", lambda: c.get("/api/calls", params={"boyut": 50})),
                              ("ara", lambda: c.get("/api/ara", params={"boyut": 50}))):
                t = time.perf_counter()
                istek()
                arayuz[ad].append(time.perf_counter() - t)
            if biten is None:
                ls = c.get("/api/calls", params={"durum": "bitti", "boyut": 1}).json().get("cagrilar") or []
                biten = ls[0]["id"] if ls else None
            if biten:
                t = time.perf_counter()
                c.post(f"/api/calls/{biten}/flagle")
                arayuz["flagle"].append(time.perf_counter() - t)

    olcer = threading.Thread(target=arayuz_olc, daemon=True) if a.arayuz else None
    if olcer:
        olcer.start()
    t0 = time.perf_counter()
    with ThreadPoolExecutor(a.esz) as havuz:
        sonuclar = list(havuz.map(bir_cagri, yukler))
    toplam = time.perf_counter() - t0
    dur.set()

    basarili = [s for s in sonuclar if s.get("durum") == "bitti"]
    hatali = [s for s in sonuclar if s.get("durum") != "bitti"]
    bekleme = sorted(s["bekleme"] for s in basarili)
    ses_saat = sum(s["ses_sn"] for s in basarili) / 3600
    print(f"\n{len(basarili)}/{a.adet} çağrı bitti, {len(hatali)} hata · toplam {toplam:.1f} sn · eşzamanlı {a.esz}")
    if basarili:
        p95 = bekleme[min(len(bekleme) - 1, int(0.95 * len(bekleme)))]
        print(f"saatte çağrı   : {len(basarili) / toplam * 3600:.0f}")
        print(f"saatte ses     : {ses_saat / (toplam / 3600):.1f} saat ses / saat "
              f"(ortalama çağrı {statistics.mean(s['ses_sn'] for s in basarili):.0f} sn)")
        print(f"bekleme        : p50 {statistics.median(bekleme):.1f} sn · p95 {p95:.1f} sn · en uzun {bekleme[-1]:.1f} sn")
        stt = [s["sureler"].get("stt_sn") for s in basarili if s["sureler"].get("stt_sn") is not None]
        rtf = [s["sureler"].get("rtf") for s in basarili if s["sureler"].get("rtf")]
        if stt:
            print(f"işçi tarafı    : STT ortalama {statistics.mean(stt):.2f} sn/çağrı · RTF ortalama "
                  f"{statistics.mean(rtf):.3f} (1'den küçük = gerçek zamandan hızlı)")
    for s in hatali[:5]:
        print("  hata:", s.get("hata"))
    if a.arayuz:
        print("arayüz (yük sırasında cevap süresi):")
        for ad, x in arayuz.items():
            if x:
                x = sorted(x)
                print(f"  {ad:7s}: {len(x)} istek · p50 {1000 * statistics.median(x):.0f} ms · "
                      f"p95 {1000 * x[min(len(x) - 1, int(0.95 * len(x)))]:.0f} ms · en uzun {1000 * x[-1]:.0f} ms")
    print("sistem (son):", c.get("/api/saglik").json())


if __name__ == "__main__":
    sys.exit(main())
