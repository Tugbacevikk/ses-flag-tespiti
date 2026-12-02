"""Konuşmacı ayırma (mono kayıt) bir ses dosyasında nerede şaşıyor? Farklı ayarları yan yana gösterir.

    python src/konusmaci_dene.py cagri.wav                 # eşik 0.2 / 0.3 / 0.4 / 0.5 ve "tam 2 kişi"
    python src/konusmaci_dene.py cagri.wav --metin --kisi 2  # seçilen ayarla her bölütün metni + rolü
    python src/konusmaci_dene.py cagri.wav --metin --esik 0.4

Model yolları backend ile aynı yerden okunur (backend/.env: DIARIZASYON_SEGMENT, DIARIZASYON_GOMME, MIHU_DIR).
Çıktıdaki zaman çizelgesi: her karakter ~2 saniye, rakam = o anda konuşan küme, '.' = sessizlik.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from flagapi.ayarlar import Ayarlar  # noqa: E402
from flagapi.konusmaci import KonusmaciAyirici, rolleri_ata  # noqa: E402
from flagapi.ses import SR, gercek_stereo_mu, oku  # noqa: E402


def cizelge(bolutler, sure: float, adim: float = 2.0) -> str:
    n = max(1, int(sure / adim) + 1)
    hucre = ["."] * n
    for b in bolutler:
        for i in range(int(b.bas / adim), min(n, int(b.bit / adim) + 1)):
            hucre[i] = str(b.konusmaci % 10)
    return "".join(hucre)


def ozet(bolutler) -> str:
    sureler: dict[int, float] = {}
    for b in bolutler:
        sureler[b.konusmaci] = sureler.get(b.konusmaci, 0) + (b.bit - b.bas)
    return " · ".join(f"küme {k}: {v:.0f} sn" for k, v in sorted(sureler.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ses")
    ap.add_argument("--esikler", type=float, nargs="+", default=[0.2, 0.3, 0.4, 0.5])
    ap.add_argument("--metin", action="store_true", help="bir ayarla STT de çalıştır, bölüt metinlerini ve rolleri yaz")
    ap.add_argument("--kisi", type=int, default=0, help="--metin için: sabit konuşmacı sayısı (0 = eşikle bul)")
    ap.add_argument("--esik", type=float, default=None, help="--metin için eşik (varsayılan backend ayarı)")
    args = ap.parse_args()

    a = Ayarlar()
    if not (a.diarizasyon_segment and a.diarizasyon_gomme):
        sys.exit("backend/.env içinde DIARIZASYON_SEGMENT ve DIARIZASYON_GOMME tanımlı değil")
    ses = oku(args.ses)
    sure = ses.shape[1] / SR
    print(f"{Path(args.ses).name}: {sure:.0f} sn · {ses.shape[0]} kanal"
          + (" · GERÇEK STEREO (backend konuşmacı ayırma kullanmaz, kanal = kişi)" if gercek_stereo_mu(ses) else ""))
    mono = ses.mean(axis=0)
    print(f"backend şu an: eşik {a.diarizasyon_esik}, sabit kişi {a.diarizasyon_kisi or 'yok'}\n")

    def calistir(kisi: int, esik: float):
        ay = KonusmaciAyirici(a.diarizasyon_segment, a.diarizasyon_gomme, konusmaci_sayisi=kisi, esik=esik)
        t = time.perf_counter()
        return ay.ayir(mono), time.perf_counter() - t

    if not args.metin:
        denemeler = [(0, e) for e in args.esikler] + [(2, 0.0)]
        for kisi, esik in denemeler:
            bolutler, sn = calistir(kisi, esik)
            ad = "tam 2 kişi" if kisi else f"eşik {esik}"
            print(f"{ad:<11} → {len({b.konusmaci for b in bolutler})} küme, {len(bolutler)} bölüt ({sn:.0f} sn)")
            print(f"   {ozet(bolutler)}")
            print(f"   {cizelge(bolutler, sure)}\n")
        print("Gerçekte kaç kişi konuşuyor ve kim ne zaman konuşuyor, ona en yakın satır hangisi?")
        return

    from flagapi.stt import MihuStt

    esik = a.diarizasyon_esik if args.esik is None else args.esik
    bolutler, _ = calistir(args.kisi, esik)
    stt = MihuStt(a.mihu_dir, a.stt_is_parcacigi)
    ham = []
    for b in bolutler:
        k = stt.yaz(b.ornekler(mono, SR))
        if k:
            ham.append({"konusmaci_no": b.konusmaci, "bas": b.bas, "bit": b.bit, "metin": " ".join(x.metin for x in k)})
    roller = rolleri_ata(ham)
    print(f"ayar: {'tam ' + str(args.kisi) + ' kişi' if args.kisi else 'eşik ' + str(esik)}\n")
    for h, rol in zip(ham, roller):
        print(f"{h['bas']:7.1f}-{h['bit']:7.1f}  küme {h['konusmaci_no']}  {rol:<10} {h['metin']}")


if __name__ == "__main__":
    main()
