import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from toparla import toparla  # noqa: E402


def test_bolunen_ayni_tur_birlesir():
    k = "kapatmak istiyorum hemen derhal".split()
    et = ["B-IPTAL", "L-IPTAL", "O", "U-IPTAL"]
    assert toparla(k, et) == ["B-IPTAL", "I-IPTAL", "I-IPTAL", "L-IPTAL"]
    k2 = "kargolarım gecikiyor artık bıktım".split()
    assert toparla(k2, ["B-SIKAYET", "L-SIKAYET", "O", "U-SIKAYET"]) == \
        ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET"]
    assert toparla(k2, ["B-SIKAYET", "L-SIKAYET", "B-SIKAYET", "L-SIKAYET"]) == \
        ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET"]


def test_arada_talep_varsa_birlesmez():
    k = "fatura yanlış kontrol edin aynısı olmuştu".split()
    et = ["B-SIKAYET", "L-SIKAYET", "O", "O", "B-SIKAYET", "L-SIKAYET"]
    assert toparla(k, et) == et


def test_uzak_ya_da_farkli_tur_birlesmez():
    k = "rezalet bir hizmet bu salak şirket".split()
    et = ["U-SIKAYET", "O", "O", "O", "U-KUFUR", "O"]
    assert toparla(k, et) == et
    k2 = "rezalet b c d berbat".split()
    et2 = ["U-SIKAYET", "O", "O", "O", "U-SIKAYET"]
    assert toparla(k2, et2) == et2


def test_tek_kelimelik_kirinti_atilir():  # 10.12 test2: «işe», «geri», «sizden» yanlış alarmları
    k = "hiç işe yaramıyor hemen geri ödeyin kapatın".split()
    et = ["O", "U-SIKAYET", "O", "O", "U-IADE", "O", "U-IPTAL"]
    assert toparla(k, et) == ["O", "O", "O", "O", "O", "O", "U-IPTAL"]


def test_dolgu_kirintisi_atilir_gercek_tek_kelime_kalir():
    k = "zaten rezalet aptal bu".split()
    et = ["U-SIKAYET", "O", "O", "O"]
    assert toparla(k, et) == ["O"] * 4
    assert toparla(k, ["O", "U-SIKAYET", "O", "O"]) == ["O", "U-SIKAYET", "O", "O"]
    assert toparla(k, ["O", "O", "O", "U-KUFUR"]) == ["O", "O", "O", "U-KUFUR"]


def test_kural_v4_kotuleme_sikayet_olur():
    from kural_v4_duzelt import duzelt

    s = {"tokenler": "bu rezalet salak sistem hiç çalışmıyor".split(),
         "etiketler": ["O", "U-KUFUR", "U-KUFUR", "O", "B-SIKAYET", "L-SIKAYET"]}
    y, n = duzelt(s)
    assert n == 1 and y["etiketler"] == ["O", "U-SIKAYET", "U-KUFUR", "O", "B-SIKAYET", "L-SIKAYET"]
