import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from stt_bozma import bozuk_kopyalar, kelime_boz, satir_boz  # noqa: E402


def test_kelime_boz_tek_degisiklik_ve_kisa_kelime():
    r = random.Random(1)
    for k in ("siktir", "iptal", "şikayet", "orospu", "rezalet"):
        for _ in range(50):
            b = kelime_boz(k, r)
            assert b and abs(len(b) - len(k)) <= 2 and b.isalpha()
    assert kelime_boz("ve", r) == "ve" and kelime_boz("12", r) == "12" and kelime_boz("a.b", r) == "a.b"


def test_satir_boz_etiketler_ayni_hiza_korunur():
    s = {"id": "d_01", "tokenler": "siz ne biçim şirketsiniz salak herifler".split(),
         "etiketler": ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET", "B-KUFUR", "L-KUFUR"], "baglam": ["merhaba"]}
    r = random.Random(3)
    kopyalar = [b for b in (satir_boz(s, r) for _ in range(40)) if b]
    assert kopyalar
    for b in kopyalar:
        assert b["id"] == "d_01-bz" and b["etiketler"] == s["etiketler"] and b["baglam"] == ["merhaba"]
        assert len(b["tokenler"]) == len(s["tokenler"]) and b["tokenler"] != s["tokenler"]
    # küfür kelimeleri daha sık bozulur
    kufur = sum(b["tokenler"][4] != "salak" for b in kopyalar)
    normal = sum(b["tokenler"][1] != "ne" for b in kopyalar)  # "ne" 2 harf: hiç bozulmaz
    assert kufur > 0 and normal == 0


def test_bozuk_kopyalar_oran_ve_tekrarlanabilir():
    satirlar = [{"id": f"d{i}_01", "tokenler": "internetim üç gündür çekmiyor".split(), "etiketler": ["O"] * 4}
                for i in range(400)]
    a, b = bozuk_kopyalar(satirlar, 0.3, 7), bozuk_kopyalar(satirlar, 0.3, 7)
    assert a == b and 80 < len(a) < 170
