"""GERÇEK çağrılarda flag başarısı: arayüzde incelenmiş (✓ / ✗ / Tür / Flag / listeye ekle) çağrılardan kesinlik ve
yakalama hesaplar. Yapay test kümelerinin göremediği şeyi ölçer: sistem gerçek konuşmada ne kadar doğru?

    python src/gercek_olc.py                      # incelenmiş bütün çağrılar
    python src/gercek_olc.py --model v4d+         # yalnız modeli bu metni içeren çağrılar
    python src/gercek_olc.py --stt whisper-tel

Nasıl sayılır (her tür için):
  doğru   (✓)            → isabet
  yanlış  (✗)            → yanlış alarm (modelin türü)
  tür     (Tür…)         → modelin türüne yanlış alarm + doğru türe kaçırılan
  eksik   (Eksik ekle)   → kaçırılan
  hiç işaretlenmemiş model flag'i → "incelenmedi" (hesaba katılmaz; çağrıyı bitirince 0 olmalı)
Kesinlik = isabet / (isabet + yanlış alarm) · Yakalama = isabet / (isabet + kaçırılan)

ÖNEMLİ: Bu çağrılara bakarak modeli/veriyi değiştirirsen ölçüm artık "kör" değildir; kör ölçüm için hiç
incelenmemiş yeni çağrıları kullan (rapor: "geliştirmede kullanılan" ve "kör" çağrılar ayrı yazılır).
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
FLAG_KARARLARI = ("dogru", "yanlis", "tur_degisti", "eksik")


def model_turu(not_: str | None) -> str | None:
    return (not_ or "").split("model_tur:", 1)[1].split()[0] if "model_tur:" in (not_ or "") else None


def cagri_say(incelemeler: list, flagler: list) -> tuple[Counter, int]:
    """(sayaç[(tür, isabet|yanlis|kacan)], incelenmemiş model flag'i sayısı). Aynı aralığa birden çok karar
    verildiyse sonuncusu geçerli."""
    son: dict[tuple, object] = {}
    for i in sorted(incelemeler, key=lambda x: (x.zaman, x.id)):
        if i.karar in FLAG_KARARLARI and i.sira_no is not None:
            son[(i.sira_no, i.kelime_bas, i.kelime_bit)] = i
    say = Counter()
    for i in son.values():
        mt, dt = model_turu(i.not_), i.dogru_tur
        if i.karar == "dogru":
            say[(dt or mt, "isabet")] += 1
        elif i.karar == "yanlis":
            say[(mt or dt, "yanlis")] += 1
        elif i.karar == "tur_degisti":
            if mt:
                say[(mt, "yanlis")] += 1
            say[(dt, "kacan")] += 1
        elif i.karar == "eksik":
            say[(dt, "kacan")] += 1
    incelenmedi = 0
    for f in flagler:
        if f.model_surumu == "elle":
            continue
        if not any(s == f.sira_no and b is not None and e is not None and b <= f.kelime_bit and e >= f.kelime_bas
                   for (s, b, e) in son):
            incelenmedi += 1
    return say, incelenmedi


def oran(a: int, b: int) -> str:
    return f"{a / (a + b):.2f}" if a + b else "  — "


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="çağrının flag modeli adında geçen metin (ör. v4d+)")
    ap.add_argument("--stt", help="STT adında geçen metin (ör. whisper-tel)")
    ap.add_argument("--db", help="varsayılan: backend ayarındaki veritabanı")
    a = ap.parse_args()

    from sqlalchemy import select

    from flagapi.ayarlar import Ayarlar
    from flagapi.db import Cagri, Flag, Inceleme, baglan

    _, Oturum = baglan(a.db or Ayarlar().db_url)
    toplam, satirlar = Counter(), []
    with Oturum() as s:
        for c in s.scalars(select(Cagri).where(Cagri.durum == "bitti").order_by(Cagri.olusturma)).all():
            if a.model and a.model not in (c.model_surumu or "") or a.stt and a.stt not in (c.stt_motoru or ""):
                continue
            inc = s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)).all()
            if not any(i.karar in FLAG_KARARLARI for i in inc):
                continue
            say, incelenmedi = cagri_say(inc, s.scalars(select(Flag).where(Flag.cagri_id == c.id)).all())
            toplam.update(say)
            isabet = sum(v for (t, k), v in say.items() if k == "isabet")
            yanlis = sum(v for (t, k), v in say.items() if k == "yanlis")
            kacan = sum(v for (t, k), v in say.items() if k == "kacan")
            satirlar.append((c.dosya_adi, (c.model_surumu or "").split(":")[0], isabet, yanlis, kacan, incelenmedi))
    if not satirlar:
        print("İncelenmiş çağrı yok: arayüzde flag'lere ✓/✗ ver ve kaçanları 'Flag / listeye ekle' ile işaretle.")
        return
    print(f"{'çağrı':<28}{'model':<38}{'isabet':>7}{'yanlış':>7}{'kaçan':>7}{'incelenmedi':>12}")
    for ad, m, i, y, k, n in satirlar:
        print(f"{ad[:27]:<28}{m[:37]:<38}{i:>7}{y:>7}{k:>7}{n:>12}{'  ← eksik inceleme' if n else ''}")
    print(f"\n{len(satirlar)} çağrı · tür başına:")
    print(f"{'tür':<10}{'isabet':>8}{'yanlış alarm':>14}{'kaçan':>8}{'kesinlik':>10}{'yakalama':>10}")
    ti = ty = tk = 0
    for t in TURLER:
        i, y, k = toplam[(t, "isabet")], toplam[(t, "yanlis")], toplam[(t, "kacan")]
        ti, ty, tk = ti + i, ty + y, tk + k
        print(f"{t:<10}{i:>8}{y:>14}{k:>8}{oran(i, y):>10}{oran(i, k):>10}")
    print(f"{'TOPLAM':<10}{ti:>8}{ty:>14}{tk:>8}{oran(ti, ty):>10}{oran(ti, tk):>10}")


if __name__ == "__main__":
    main()
