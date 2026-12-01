import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from stt_bicimi import stt_bicimine_cevir  # noqa: E402


def test_noktalama_atilir_etiketler_korunur():
    tok = ["İnternetim", "üç", "gündür", "çekmiyor", ",", "IPTAL", "edin", "!"]
    et = ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET", "O", "B-IPTAL", "L-IPTAL", "O"]
    assert stt_bicimine_cevir(tok, et) == (
        ["internetim", "üç", "gündür", "çekmiyor", "ıptal", "edin"],
        ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET", "B-IPTAL", "L-IPTAL"])


def test_ic_noktalama_ve_kufur_bolmesi():
    tok = ["hiç", ".", ".", ".", "çalışmıyor", "salak", "sistem"]
    et = ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET", "U-KUFUR", "O"]
    assert stt_bicimine_cevir(tok, et) == (
        ["hiç", "çalışmıyor", "salak", "sistem"], ["B-SIKAYET", "L-SIKAYET", "U-KUFUR", "O"])


def test_kesme_isareti_kalir():
    assert stt_bicimine_cevir(["Telekom'un", "hattı"], ["O", "O"])[0] == ["telekom'un", "hattı"]
