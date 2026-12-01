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
    assert et == ["O", "U-KUFUR", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]  # "bu" kırıntısı atılır


def test_kirinti_atilir_ama_tek_kelimelik_gercek_flag_kalir():
    _, et, _ = bilou_cevir("salak sistem", [{"tur": "SIKAYET", "metin": "salak sistem"}, {"tur": "KUFUR", "metin": "salak"}])
    assert et == ["U-KUFUR", "O"]
    _, et, _ = bilou_cevir("ya rezalet", [{"tur": "KUFUR", "metin": "rezalet"}])
    assert et == ["O", "U-KUFUR"]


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
        ("KUFUR", "salak"), ("SIKAYET", "internet yine çekmiyor")]


def test_eski_bicim():
    sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
    from donustur import eski_bicim
    assert eski_bicim({"id": "dlg_00000", "model": "qwen2.5:7b", "siralar": []})
    assert not eski_bicim({"id": "dlg_00010", "diyalog_modeli": "gemini", "siralar": []})
    assert not eski_bicim({"id": "gercek_x", "kaynak": "nanelimon_sikayet", "siralar": []})


def test_iade_turu():
    from bilou import bilou_cevir
    from etiketler import ETIKET_LISTESI
    assert "B-IADE" in ETIKET_LISTESI and len(ETIKET_LISTESI) == 17
    tok, et, uy = bilou_cevir("üyeliği iptal edin paramı iade edin",
                              [{"tur": "IPTAL", "metin": "üyeliği iptal edin"}, {"tur": "IADE", "metin": "paramı iade edin"}])
    assert et == ["B-IPTAL", "I-IPTAL", "L-IPTAL", "B-IADE", "I-IADE", "L-IADE"] and not uy
