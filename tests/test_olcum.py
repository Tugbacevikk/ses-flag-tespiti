import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from degerlendir import karsilastir  # noqa: E402
from uctan_uca import flag_eslestir, normal, wer  # noqa: E402


def sp(tur, b, e, m=""):
    return {"tur": tur, "bas": b, "bit": e, "metin": m}


def test_karsilastir_katı_esnek():
    g = [sp("SIKAYET", 0, 3, "kargoyu tam 8 gün bekledim"), sp("IPTAL", 6, 8)]
    t = [sp("SIKAYET", 0, 2, "kargoyu tam 8"), sp("KUFUR", 10, 10)]
    k = karsilastir(g, t)
    assert k["katı_dogru"] == []                                       # sınır farklı → katı yanlış
    assert len(k["esnek_dogru_tahmin"]) == 1 and len(k["sinir_farki"]) == 1   # esnek doğru
    assert [x["tur"] for x in k["kacirilan"]] == ["IPTAL"] and [x["tur"] for x in k["yanlis_alarm"]] == ["KUFUR"]


def test_wer_ve_normal():
    assert normal("İptal ETMEK istiyorum!") == ["iptal", "etmek", "istiyorum"]
    assert wer(["a", "b", "c"], ["a", "x", "c", "d"]) == (2, 3)
    assert wer([], []) == (0, 0)


def test_flag_eslestir():
    dogru = {"siralar": [
        {"konusmaci": "TEMSILCI", "bas": 0.5, "bit": 2.0, "flagler": []},
        {"konusmaci": "MUSTERI", "bas": 2.5, "bit": 5.0, "flagler": [{"tur": "IPTAL"}, {"tur": "SIKAYET"}]},
    ]}
    sistem = [{"tur": "IPTAL", "bas": 3.0, "bit": 4.0}, {"tur": "KUFUR", "bas": 1.0, "bit": 1.2}]
    s = flag_eslestir(dogru, sistem)
    assert s["IPTAL"] == {"dogru": 1, "sistem": 1, "eslesen_sistem": 1, "bulunan_dogru": 1}
    assert s["SIKAYET"]["bulunan_dogru"] == 0 and s["KUFUR"]["eslesen_sistem"] == 0


def test_bilinmeyen_tur_yok_sayilir():
    dogru = {"siralar": [{"konusmaci": "MUSTERI", "bas": 0, "bit": 2, "flagler": [{"tur": "BILGI"}, {"tur": "IPTAL"}]}]}
    s = flag_eslestir(dogru, [{"tur": "IPTAL", "bas": 1, "bit": 1.5}])
    assert s["IPTAL"]["bulunan_dogru"] == 1


def test_hizali_eslestirme_metinle():
    from uctan_uca import hizali_eslestir
    dogru = {"siralar": [
        {"konusmaci": "TEMSILCI", "metin": "Nasıl yardımcı olabilirim?", "flagler": []},
        {"konusmaci": "MUSTERI", "metin": "Üç gündür internetim yok, paramı iade edin.",
         "flagler": [{"tur": "SIKAYET", "metin": "Üç gündür internetim yok"}, {"tur": "IADE", "metin": "paramı iade edin"}]},
    ]}
    # STT bir kelimeyi yanlış duymuş ("internet"), saniyeler hiç yok; İADE'yi kaçırmış, fazladan KÜFÜR bulmuş
    tr = {"siralar": [
        {"konusmaci": "TEMSILCI", "kelimeler": [{"metin": w, "etiket": "O"} for w in "nasıl yardımcı olabilirim".split()]},
        {"konusmaci": "MUSTERI", "kelimeler": [
            {"metin": "üç", "etiket": "B-SIKAYET"}, {"metin": "gündür", "etiket": "I-SIKAYET"},
            {"metin": "internet", "etiket": "I-SIKAYET"}, {"metin": "yok", "etiket": "L-SIKAYET"},
            {"metin": "paramı", "etiket": "O"}, {"metin": "iade", "etiket": "O"}, {"metin": "edin", "etiket": "O"},
            {"metin": "salak", "etiket": "U-KUFUR"}]},
    ]}
    s = hizali_eslestir(dogru, tr)
    assert s["SIKAYET"] == {"dogru": 1, "sistem": 1, "eslesen_sistem": 1, "bulunan_dogru": 1}
    assert s["IADE"]["dogru"] == 1 and s["IADE"]["bulunan_dogru"] == 0
    assert s["KUFUR"]["sistem"] == 1 and s["KUFUR"]["eslesen_sistem"] == 0
    assert s["_cagri"] == {"dogru": ["IADE", "SIKAYET"], "sistem": ["KUFUR", "SIKAYET"]}
