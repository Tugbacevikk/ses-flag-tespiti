import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from bilou import bilou_cevir, bilou_to_spans  # noqa: E402


def test_basit_iptal():
    tok, et, uy = bilou_cevir("Merhaba aboneliğimi iptal etmek istiyorum lütfen.",
                              [{"tur": "IPTAL", "metin": "aboneliğimi iptal etmek istiyorum"}])
    assert uy == []
    assert et == ["O", "B-IPTAL", "I-IPTAL", "I-IPTAL", "L-IPTAL", "O", "O"]


def test_tek_kelime_unit():
    tok, et, _ = bilou_cevir("Siz ne beceriksizsiniz ya!", [{"tur": "KUFUR", "metin": "beceriksizsiniz"}])
    assert et == ["O", "O", "U-KUFUR", "O", "O"]


def test_kufur_sikayeti_boler():
    tok, et, _ = bilou_cevir(
        "bu salak internet yine çekmiyor",
        [{"tur": "SIKAYET", "metin": "bu salak internet yine çekmiyor"}, {"tur": "KUFUR", "metin": "salak"}],
    )
    assert et == ["U-SIKAYET", "U-KUFUR", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]


def test_buyuk_kucuk_harf_ve_noktalama():
    tok, et, uy = bilou_cevir("Hattımı KAPATIN artık!", [{"tur": "IPTAL", "metin": "hattımı kapatın!"}])
    assert uy == []
    assert et == ["B-IPTAL", "L-IPTAL", "O", "O"]


def test_kesme_isareti_tek_token():
    tok, _, _ = bilou_cevir("Türk Telekom'un hizmeti kötü", [])
    assert tok == ["Türk", "Telekom'un", "hizmeti", "kötü"]


def test_bulunamayan_flag_uyari():
    _, et, uy = bilou_cevir("internetim yavaş", [{"tur": "SIKAYET", "metin": "faturam yüksek"}])
    assert et == ["O", "O"] and len(uy) == 1


def test_ayni_tur_yan_yana_iki_flag_birlesmez():
    _, et, _ = bilou_cevir("modem bozuk fatura yüksek",
                           [{"tur": "SIKAYET", "metin": "modem bozuk"}, {"tur": "SIKAYET", "metin": "fatura yüksek"}])
    assert et == ["B-SIKAYET", "L-SIKAYET", "B-SIKAYET", "L-SIKAYET"]


def test_geri_donusum():
    tok, et, _ = bilou_cevir("bu salak internet yine çekmiyor",
                             [{"tur": "SIKAYET", "metin": "bu salak internet yine çekmiyor"},
                              {"tur": "KUFUR", "metin": "salak"}])
    spanlar = bilou_to_spans(tok, et)
    assert [(s["tur"], s["metin"]) for s in spanlar] == [
        ("SIKAYET", "bu"), ("KUFUR", "salak"), ("SIKAYET", "internet yine çekmiyor")]
