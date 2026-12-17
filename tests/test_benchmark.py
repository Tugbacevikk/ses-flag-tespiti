"""benchmark.py saf yardımcıları ve bölümleri (sahte modellerle; GLiNER / ONNX gerekmez)."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import benchmark as bm  # noqa: E402


def test_parcala():
    assert bm.parcala(10, "4 kelime", random.Random(1)) == [(0, 4), (4, 8), (8, 10)]
    for bicim, k in (("2 parça", 2), ("3 parça", 3)):
        p = bm.parcala(9, bicim, random.Random(3))
        assert len(p) == k and p[0][0] == 0 and p[-1][1] == 9 and all(a < b for a, b in p)
        assert all(p[i][1] == p[i + 1][0] for i in range(k - 1))
    assert bm.parcala(2, "3 parça", random.Random(1)) == [(0, 1), (1, 2)]  # kelimeden çok parça olmaz


def test_skor_ve_korunan():
    g = [{"IPTAL"}, {"IPTAL", "SIKAYET"}, set(), {"IADE"}]
    t = [{"IPTAL"}, {"SIKAYET"}, {"IPTAL"}, set()]
    s = bm.skor(g, t)
    assert s["IPTAL"]["ornek"] == 2 and s["IPTAL"]["yanlis"] == 1 and abs(s["IPTAL"]["f1"] - 0.5) < 1e-9
    assert s["KUFUR"]["f1"] is None and s["IADE"]["f1"] == 0.0 and s["kacan"] == 2 and s["tam"] == 0.25
    k = bm.korunan([{"IPTAL"}, {"IPTAL"}, set(), set()], [{"IPTAL"}, set(), set(), set()], g)
    assert k["IPTAL"] == 0.5 and k["KUFUR"] is None
    assert bm.uzunluk_kovasi(2) == "1–3" and bm.uzunluk_kovasi(40) == "13+"


def test_parca_dogrulari_hizalama():
    dogru = {"siralar": [
        {"konusmaci": "TEMSILCI", "metin": "nasıl yardımcı olabilirim", "flagler": []},
        {"konusmaci": "MUSTERI", "metin": "aboneliğimi iptal etmek istiyorum çünkü internet sürekli kopuyor",
         "flagler": [{"tur": "IPTAL", "metin": "aboneliğimi iptal etmek istiyorum"},
                     {"tur": "SIKAYET", "metin": "internet sürekli kopuyor"}]}]}
    kel = lambda m, e=None: [{"metin": w, "etiket": (e or {}).get(i, "O")} for i, w in enumerate(m.split())]  # noqa: E731
    tr = {"siralar": [
        {"konusmaci": "TEMSILCI", "kelimeler": kel("nasıl yardımcı olabilirim")},
        {"konusmaci": "MUSTERI", "kelimeler": kel("aboneliğimi iptal", {1: "U-IPTAL"})},  # ses tanıma bölmüş
        {"konusmaci": "MUSTERI", "kelimeler": kel("etmek istiyorum çünkü")},
        {"konusmaci": "MUSTERI", "kelimeler": kel("internet sürekli kopuyor")}]}
    p = bm.parca_dogrulari(dogru, tr)
    assert [x["uzunluk"] for x in p] == [2, 3, 3]  # temsilci parçası alınmaz
    assert p[0]["dogru"] == {"IPTAL"} and p[0]["bizim"] == {"IPTAL"}
    assert p[1]["dogru"] == {"IPTAL"} and p[1]["bizim"] == set()  # parça bölündü: sistem bu parçada bulmadı
    assert p[2]["dogru"] == {"SIKAYET"} and p[2]["metin"] == "internet sürekli kopuyor"


class SahteBizim:
    """'iptal' içeren parçaya U-IPTAL koyar."""
    sure, adet = 0.0, 0

    def etiketle(self, cumleler, baglamlar=None):
        self.adet += len(cumleler)
        return [["U-IPTAL" if w == "iptal" else "O" for w in c] for c in cumleler]


class SahteGliner(bm.Gliner):
    def __init__(self):
        self.esik, self.sure, self.adet = dict.fromkeys(bm.TURLER, 0.5), 0.0, 0

    def olasilik(self, metinler):  # "iptal" ve "istiyorum" birlikteyse emin
        self.adet += len(metinler)
        return [{"IPTAL": 0.9 if "iptal" in m and "istiyorum" in m else 0.3} for m in metinler]


def test_parca_bolumu_baglamsiz_model_parcada_kaybeder():
    satirlar = [{"tokenler": "lütfen aboneliğimi iptal etmek istiyorum hemen".split(),
                 "etiketler": ["O", "B-IPTAL", "I-IPTAL", "I-IPTAL", "L-IPTAL", "O"], "baglam": []}] * 5
    m = bm.parca_bolumu(SahteBizim(), SahteGliner(), satirlar, tohum=1)
    metin = "\n".join(m)
    assert "bizim · 4 kelime" in metin and "GLiNER · 4 kelime" in metin and "korunan" in metin


def test_metin_bolumu_ve_esik():
    satirlar = [{"tokenler": "iptal etmek istiyorum".split(), "etiketler": ["B-IPTAL", "I-IPTAL", "L-IPTAL"]},
                {"tokenler": "merhaba".split(), "etiketler": ["O"]}]
    gl = SahteGliner()
    m = bm.metin_bolumu(SahteBizim(), gl, satirlar, "deneme", esik_sec=True)
    assert any("F1 IPTAL (örnek 1)" in x for x in m) and gl.esik["IPTAL"] > 0.3


def test_dayanikli_yeniden_dener(monkeypatch):
    import httpx

    sayac = {"n": 0}

    def isleyici(istek):
        sayac["n"] += 1
        if sayac["n"] < 3:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return httpx.Response(200, json={"durum": "bitti"})

    monkeypatch.setattr(bm.time, "sleep", lambda s: None)
    c = httpx.Client(transport=httpx.MockTransport(isleyici), base_url="http://x")
    assert bm.dayanikli(c, "GET", "/api/jobs/1").json() == {"durum": "bitti"} and sayac["n"] == 3


def test_karsilastir_sozluk_uygula():
    from karsilastir import sozluk_uygula

    assert sozluk_uygula(["siz", "salaksınız"], ["O", "O"]) == ["O", "U-KUFUR"]
    assert sozluk_uygula(["bu", "salak"], ["B-SIKAYET", "L-SIKAYET"]) == ["B-SIKAYET", "L-SIKAYET"]
    assert sozluk_uygula(["orospu", "çocuğu"], ["O", "O"]) == ["B-KUFUR", "L-KUFUR"]


def test_karsilastir_kufur_oyma():
    from karsilastir import sozluk_uygula

    et = ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET"]
    k = ["bu", "salak", "sistem", "çöktü"]
    assert sozluk_uygula(k, et) == et  # oymasız: model ŞİKAYET dediyse dokunmaz
    assert sozluk_uygula(k, et, oy=True) == ["U-SIKAYET", "U-KUFUR", "B-SIKAYET", "L-SIKAYET"]
    kuf = ["O", "U-KUFUR", "O", "O"]
    assert sozluk_uygula(k, kuf, oy=True) == kuf
