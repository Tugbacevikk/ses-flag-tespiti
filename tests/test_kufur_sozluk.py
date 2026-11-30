import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from bilou import tokenize  # noqa: E402
from kufur_sozluk import kufur_bul  # noqa: E402


def bul(metin):
    k = [t[0] for t in tokenize(metin)]
    return [" ".join(k[b:e + 1]) for b, e in kufur_bul(k)]


def test_acik_kufurler():
    assert bul("İyi gün taraftarlığı yapan herkes orospu çocugudur") == ["orospu çocugudur"]
    assert bul("Manyak mısın bilader") == ["Manyak"]
    assert bul("siz ne SALAKSINIZ ya, amk") == ["SALAKSINIZ", "amk"]
    assert bul("köpek oğlu köpek") == ["köpek oğlu"]


def test_masum_kelimeler_yakalanmaz():
    # şikayet (sikayet), mal, it, köpek, psikopat, ananas, gotik, bokser...
    assert bul("Şikayetim var, malın bir kısmı bozuk, köpekleri döver bu psikopat oluyorlar") == []
    assert bul("ananas aldım, gotik müzik, bokser köpeği, rezalet bir hizmet") == []
