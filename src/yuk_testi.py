"""Yük testi: aynı anda çok sayıda çağrı yükleyip sistemin saatte kaç çağrı işlediğini ölçer.

    python src/yuk_testi.py data/ses --adet 40 --esz 8 --api http://localhost:8001
    python src/yuk_testi.py data/ses --adet 20 --esz 1        # tek tek: aşama süreleri (işlemci ölçümü)

Sonda aşama süreleri yazılır (ses okuma, STT, konuşmacı ayırma, flag modeli, anlamdan bul, toplam; ortanca, p95 ve
ses dakikası başına) ve RTF. İşlemci ölçümü için backend ekran kartı kapalı başlatılır (CUDA_VISIBLE_DEVICES=-1,
WHISPER_CIHAZ=cpu) ve --esz 1 kullanılır (çağrılar birbirini beklemesin, süre yalnız işi göstersin).

Klasördeki ses dosyaları sırayla kullanılır; her yüklemeye çok küçük bir gürültü eklenir ki backend aynı dosyayı
"daha önce işlendi" diye atlamasın. Ölçülenler: toplam süre, saatte çağrı, saatte işlenen ses saati,
çağrı başına bekleme (yükleme → sonuç) p50/p95, hata sayısı, sağlık ucundaki kuyruk durumu.
Not: thread modunda (Redis yok) kapasite ISCI_SAYISI ile, Redis modunda çalışan işçi sayısıyla sınırlıdır.

--kaynak: backend'in (API portunu dinleyen süreç ve alt süreçleri; Redis modunda işçiler için --pid) bellek (RAM) ve
işlemci kullanımını saniyede bir örnekler: başlangıç / tepe / son RAM, ortalama ve tepe işlemci; ilk ve son çeyrek
RAM ortancası karşılaştırılır (sürekli artış = olası bellek sızıntısı). psutil gerekir.

--uzunluk DK: klasördeki sesleri arka arkaya ekleyip her yüklemeyi DK dakikalık tek çağrı yapar (1, 5, 15, 30 dk
ölçümü; yeni ses kaydı gerekmez). Aynı örnekleme hızı ve kanal sayısındaki dosyalar kullanılır, FLAC olarak gönderilir.

    python src/yuk_testi.py data/ses --adet 3 --esz 1 --uzunluk 30 --kaynak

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


def _uzun(dosyalar: list[Path], dk: float, n: int) -> tuple[bytes, float]:
    """Dosyaları (aynı sr/kanal) art arda ekleyip dk dakikalık ses; aralara 0,5 sn sessizlik. → (FLAC baytları, sn)"""
    import numpy as np
    import soundfile as sf

    ilk = sf.info(dosyalar[0])
    uygun = [p for p in dosyalar if (i := sf.info(p)).samplerate == ilk.samplerate and i.channels == ilk.channels]
    hedef, parcalar, toplam = int(dk * 60 * ilk.samplerate), [], 0
    bosluk = np.zeros((ilk.samplerate // 2, ilk.channels), "float32")
    sira = n
    while toplam < hedef:
        v, _ = sf.read(uygun[sira % len(uygun)], dtype="float32", always_2d=True)
        sira += 1
        parcalar += [v, bosluk]
        toplam += len(v) + len(bosluk)
    ses = np.concatenate(parcalar)[:hedef]
    ses = ses + np.random.default_rng(n).normal(0, 1e-4, ses.shape).astype("float32")
    tampon = io.BytesIO()
    sf.write(tampon, ses, ilk.samplerate, format="FLAC")
    return tampon.getvalue(), len(ses) / ilk.samplerate


class KaynakIzleyici:
    """Backend süreçlerinin RAM ve işlemci kullanımını arka planda saniyede bir örnekler."""

    def __init__(self, port: int, pidler: list[int], aralik: float = 1.0):
        import psutil

        self.psutil, self.aralik = psutil, aralik
        kok = set(pidler)
        if not kok:
            try:
                kok = {b.pid for b in psutil.net_connections("tcp")
                       if b.laddr and b.laddr.port == port and b.status == psutil.CONN_LISTEN and b.pid}
            except (psutil.AccessDenied, PermissionError):
                kok = set()
        if not kok:
            raise SystemExit(f"{port} portunu dinleyen süreç bulunamadı; --pid ile verin")
        self.surecler = []
        for pid in kok:
            p = psutil.Process(pid)
            self.surecler += [p, *p.children(recursive=True)]
        self.ornekler: list[tuple[float, float, float]] = []  # (zaman, RAM MB, işlemci %)
        import threading

        self._dur = threading.Event()
        self._is = threading.Thread(target=self._dongu, daemon=True)

    def _olc(self) -> tuple[float, float]:
        ram = cpu = 0.0
        for p in self.surecler:
            try:
                ram += p.memory_info().rss / 2**20
                cpu += p.cpu_percent(None)
            except self.psutil.Error:
                continue
        return ram, cpu

    def _dongu(self) -> None:
        self._olc()  # cpu_percent ilk çağrıda 0 döner
        while not self._dur.wait(self.aralik):
            ram, cpu = self._olc()
            self.ornekler.append((time.perf_counter(), ram, cpu))

    def baslat(self) -> None:
        self._is.start()

    def rapor(self) -> None:
        self._dur.set()
        self._is.join(timeout=5)
        x = self.ornekler
        if len(x) < 4:
            print("kaynak: yeterli örnek yok")
            return
        ram, cpu = [r for _, r, _ in x], [c for _, _, c in x]
        ceyrek = max(1, len(x) // 4)
        bas, son = statistics.median(ram[:ceyrek]), statistics.median(ram[-ceyrek:])
        cekirdek = self.psutil.cpu_count() or 1
        print(f"\nkaynak ({len(self.surecler)} süreç, {len(x)} örnek, {cekirdek} mantıksal çekirdek):")
        print(f"  RAM      : başta {ram[0]:.0f} MB · tepe {max(ram):.0f} MB · sonda {ram[-1]:.0f} MB")
        print(f"  işlemci  : ortalama %{statistics.mean(cpu):.0f} · tepe %{max(cpu):.0f} "
              f"(%100 = 1 çekirdek; makinenin tamamı %{100 * cekirdek})")
        artis = son - bas
        print(f"  sızıntı  : ilk çeyrek ortanca {bas:.0f} MB → son çeyrek {son:.0f} MB ({artis:+.0f} MB)"
              + ("  ⚠ sürekli artış olabilir, daha uzun ölçün" if artis > max(200, 0.2 * bas) else "  (kararlı)"))


ASAMALAR = [("okuma_sn", "ses okuma"), ("stt_sn", "ses tanıma (STT, konuşmacı ayırma dahil)"),
            ("konusmaci_ayirma_sn", "  └ konuşmacı ayırma (mono)"), ("flag_model_sn", "flag modeli"),
            ("anlam_sn", "anlamdan bul"), ("flag_sn", "flag aşaması toplam (model + filtre + liste + anlam)"),
            ("toplam_sn", "çağrı toplam")]


def asama_ozeti(basarili: list[dict]) -> None:
    """İşçinin kaydettiği aşama süreleri (sn/çağrı) ve RTF; mono ve stereo ayrı (işlemcide STT kanal başına çalışır)."""
    def yuzde(x, q):
        x = sorted(x)
        return x[min(len(x) - 1, int(q * len(x)))]

    for ad, grup in (("hepsi", basarili), ("stereo", [s for s in basarili if s["sureler"].get("stereo")]),
                     ("mono", [s for s in basarili if s["sureler"].get("stereo") is False])):
        if not grup or (ad != "hepsi" and len(grup) == len(basarili)):
            continue
        ses = [s["ses_sn"] for s in grup]
        print(f"\naşama süreleri ({ad}, {len(grup)} çağrı, ortalama ses {statistics.mean(ses):.0f} sn):")
        print(f"  {'aşama':52s} {'ortanca':>8s} {'p95':>8s}  {'ses dakikası başına':>20s}")
        for anahtar, baslik in ASAMALAR:
            ciftler = [(s["sureler"][anahtar], s["ses_sn"]) for s in grup
                       if isinstance(s["sureler"].get(anahtar), (int, float))]
            if not ciftler:
                continue
            x = [v for v, _ in ciftler]
            dk = statistics.mean(v / (sn / 60) for v, sn in ciftler if sn)
            print(f"  {baslik:52s} {statistics.median(x):7.2f}s {yuzde(x, 0.95):7.2f}s  {dk:18.2f}s")
        rtf = [s["sureler"]["rtf"] for s in grup if s["sureler"].get("rtf")]
        if rtf:
            print(f"  RTF (işlem süresi / ses süresi): ortanca {statistics.median(rtf):.3f} · p95 {yuzde(rtf, 0.95):.3f}"
                  f" → bir işçi saatte ~{1 / statistics.median(rtf):.1f} saat ses işler")


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--adet", type=int, default=40, help="toplam yüklenecek çağrı")
    ap.add_argument("--esz", type=int, default=8, help="aynı anda yükleyen istemci")
    ap.add_argument("--tohum", type=int, default=0,
                    help="eklenen gürültünün tohumu: aynı klasörü ikinci kez ölçerken farklı verin (yoksa backend "
                         "aynı dosyayı 'daha önce işlendi' diye atlar)")
    ap.add_argument("--arayuz", action="store_true", help="yük sırasında arayüz uçlarının cevap süresini de ölç")
    ap.add_argument("--kaynak", action="store_true", help="backend'in RAM ve işlemci kullanımını ölç (psutil)")
    ap.add_argument("--pid", type=int, action="append", default=[],
                    help="izlenecek süreç (Redis modunda işçi); verilmezse API portunu dinleyen süreç")
    ap.add_argument("--uzunluk", type=float, help="her çağrı bu kadar dakika (klasördeki sesler art arda eklenir)")
    a = ap.parse_args()

    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    dosyalar = sorted(p for p in Path(a.klasor).iterdir() if p.suffix.lower() in UZANTI)
    if not dosyalar:
        sys.exit("klasörde .wav/.flac/.ogg yok")
    c = httpx.Client(base_url=a.api, timeout=600, headers=basliklar)
    print("sistem:", c.get("/api/saglik").json())
    print(f"{a.adet} çağrı hazırlanıyor ({len(dosyalar)} farklı dosyadan)...")
    if a.uzunluk:  # büyük dosyalar: bellekte toplu tutulmaz, yükleme anında üretilir
        yukler = [(f"yuk_{a.tohum}_{i:04d}_{a.uzunluk:g}dk.flac", None) for i in range(a.adet)]
    else:
        yukler = [(f"yuk_{a.tohum}_{i:04d}_{dosyalar[i % len(dosyalar)].name}",
                   _degistir(dosyalar[i % len(dosyalar)], a.tohum * 100_000 + i))
                  for i in range(a.adet)]
    from urllib.parse import urlparse

    izleyici = KaynakIzleyici(urlparse(a.api).port or 80, a.pid) if a.kaynak else None

    def bir_cagri(ad_veri):
        ad, veri = ad_veri
        if veri is None:
            veri, _ = _uzun(dosyalar, a.uzunluk, a.tohum * 100_000 + int(ad.split("_")[2]))
        t0 = time.perf_counter()
        r = c.post("/api/calls", files={"dosya": (ad, veri, "audio/flac" if ad.endswith(".flac") else "audio/wav")})
        if r.status_code != 202:
            return {"hata": f"yükleme {r.status_code}: {r.text[:120]}"}
        is_id, cagri = r.json()["is_id"], r.json()["cagri_id"]
        while True:
            try:
                d = c.get(f"/api/jobs/{is_id}").json()
            except httpx.TransportError:  # sunucu yük altındayken boşta bağlantıyı kapatmış olabilir: yeniden dene
                time.sleep(1)
                continue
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
    if izleyici:
        izleyici.baslat()
    t0 = time.perf_counter()
    with ThreadPoolExecutor(a.esz) as havuz:
        sonuclar = list(havuz.map(bir_cagri, yukler))
    toplam = time.perf_counter() - t0
    dur.set()
    if izleyici:
        izleyici.rapor()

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
        asama_ozeti(basarili)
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
