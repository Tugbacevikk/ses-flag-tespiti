import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gercek_olc import cagri_say  # noqa: E402

T0 = datetime(2026, 12, 9)


def inc(i, karar, sira, b, e, dogru=None, model=None, dk=0):
    return NS(id=i, karar=karar, sira_no=sira, kelime_bas=b, kelime_bit=e, dogru_tur=dogru,
              not_=f"model_tur:{model}" if model else None, zaman=T0 + timedelta(minutes=dk))


def flag(sira, b, e, surum="v4"):
    return NS(sira_no=sira, kelime_bas=b, kelime_bit=e, model_surumu=surum)


def test_sayim():
    incelemeler = [
        inc(1, "dogru", 1, 0, 1, dogru="SIKAYET", model="SIKAYET"),
        inc(2, "yanlis", 2, 3, 3, model="KUFUR"),
        inc(3, "tur_degisti", 3, 0, 2, dogru="IADE", model="IPTAL"),
        inc(4, "eksik", 4, 1, 2, dogru="SIKAYET"),
        inc(5, "konusmaci", 5, None, None, dogru="MUSTERI"),       # flag kararı değil
        inc(6, "yanlis", 6, 0, 0, model="SIKAYET", dk=0),
        inc(7, "dogru", 6, 0, 0, dogru="SIKAYET", model="SIKAYET", dk=5),  # fikir değişti: son karar geçerli
    ]
    flagler = [flag(1, 0, 1), flag(3, 0, 2), flag(4, 1, 2, "elle"), flag(6, 0, 0), flag(7, 2, 4)]
    say, incelenmedi = cagri_say(incelemeler, flagler)
    assert say[("SIKAYET", "isabet")] == 2 and say[("KUFUR", "yanlis")] == 1
    assert say[("IPTAL", "yanlis")] == 1 and say[("IADE", "kacan")] == 1 and say[("SIKAYET", "kacan")] == 1
    assert incelenmedi == 1  # yalnız 7. sıradaki flag'e karar verilmemiş
