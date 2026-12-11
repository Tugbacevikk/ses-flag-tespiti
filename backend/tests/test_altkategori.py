import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import bekle, istemci, ses_uret  # noqa: E402,F401

from flagapi.altkategori import alt_kategori  # noqa: E402


@pytest.mark.parametrize("tur,metin,beklenen", [
    ("SIKAYET", "kargo hala gelmedi", "gecikme"),
    ("SIKAYET", "faturam bu ay çok yüksek geldi", "fiyat"),
    ("SIKAYET", "temsilciniz çok kaba davrandı", "personel"),
    ("SIKAYET", "modem sürekli bozuluyor", "kalite"),
    ("SIKAYET", "uygulamadan para transferi yapmaya çalıştım ama hata veriyor", "kalite"),
    ("IPTAL", "üyeliğimi iptal etmek istiyorum", "uyelik"),
    ("IPTAL", "siparişimi iptal edin", "siparis"),
    ("IPTAL", "hattımı kapatın", "abonelik"),
    ("IPTAL", "başka bir firmaya geçeceğim", "hizmet"),
    ("IADE", "paramı geri gönderin", "ucret_iadesi"),
    ("IADE", "ürünü iade etmek istiyorum", "urun_iadesi"),
    ("IADE", "depozitomu geri istiyorum", "geri_odeme"),
])
def test_kurallar(tur, metin, beklenen):
    w = metin.split()
    assert alt_kategori(tur, w, w) == beklenen


def test_baglam_ve_kisa_kok():
    assert alt_kategori("KUFUR", ["salak"], ["salak"]) is None
    assert alt_kategori("SIKAYET", ["artık", "yeter"], ["artık", "yeter"], ["kargom", "hala", "gelmedi"]) == "gecikme"
    assert alt_kategori("IPTAL", ["iptal", "edin"], ["bir", "hata", "var", "iptal", "edin"]) == "diger"  # "hata" ≠ "hat"
    assert alt_kategori("SIKAYET", ["zamanında", "gelmedi"], []) == "gecikme"  # "zaman" ≠ "zam"


def test_api_alt_kategori(istemci):
    wav = ses_uret([(0, 0.5, 1.0), (0, 3.5, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("k.wav", wav)}).json()
        bekle(c, r["is_id"])
        fl = {f["tur"]: f["alt_kategori"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert fl["IPTAL"] == "abonelik" and fl["SIKAYET"] == "gecikme"
        ara = c.get("/api/ara", params={"alt_kategori": "abonelik"}).json()
        assert [x["tur"] for x in ara["sonuclar"]] == ["IPTAL"] and ara["sonuclar"][0]["alt_kategori"] == "abonelik"
        assert c.get("/api/reports/summary").json()["alt_kategoriler"]["IPTAL"] == {"abonelik": 1}
