"""uret.py'nin LLM olmadan (sahte LLM ile) testi."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from bilou import bilou_cevir, tokenize  # noqa: E402
from uret import KISISEL_VERI, diyalog_uret, kaliplari_oku, kufur_ekle, sira_etiketle  # noqa: E402

KOK = Path(__file__).parent.parent


def sahte_llm(diyalog: dict, etiketler: dict[str, dict]):
    """Diyalog isteğine sabit diyalog, etiket isteğine metne göre sabit cevap döner."""
    def cagir(sistem, mesajlar, sema, model):
        if "flagler" in sema["properties"]:
            son = mesajlar[-1]["content"]
            for anahtar, cevap in etiketler.items():
                if anahtar in son:
                    return cevap
            return {"flagler": []}
        return diyalog
    return cagir


def test_sira_etiketle_gecersizleri_atar_ve_noktalamayi_kirpar():
    llm = sahte_llm({}, {"internetim": {"flagler": [
        {"tur": "SIKAYET", "bas": 2, "bit": 6},      # sondaki "," kırpılmalı → 2-5
        {"tur": "BILGI", "bas": 0, "bit": 0},        # bilinmeyen tür
        {"tur": "IPTAL", "bas": 9, "bit": 99},       # aralık dışı
        {"tur": "IPTAL", "bas": 4, "bit": 5},        # SIKAYET ile çakışıyor
    ]}})
    flagler, gecersiz = sira_etiketle(llm, "m", None, "Merhaba , üç gündür internetim çekmiyor , ya")
    assert flagler == [{"tur": "SIKAYET", "bas": 2, "bit": 5, "metin": "üç gündür internetim çekmiyor"}]
    assert gecersiz == 3


def test_kufur_ekle_dogru_kelimeyi_isaretler():
    sira = {"konusmaci": "MUSTERI", "metin": "Modem yine kapandı.", "flagler": []}
    kufur_ekle(sira, "Siz ne [beceriksiz] insanlarsınız.")
    assert sira["metin"] == "Modem yine kapandı. Siz ne beceriksiz insanlarsınız."
    tok, et, uy = bilou_cevir(sira["metin"], sira["flagler"])
    assert uy == [] and tok[et.index("U-KUFUR")] == "beceriksiz"


def test_kufur_ekle_cok_kelimeli():
    sira = {"metin": "Yeter artık", "flagler": []}
    kufur_ekle(sira, "[Allah belanızı versin]!")
    tok, et, _ = bilou_cevir(sira["metin"], sira["flagler"])
    assert [t for t, e in zip(tok, et) if e != "O"] == ["Allah", "belanızı", "versin"]


def test_kaliplar_dosyasi_gecerli():
    kaliplar = kaliplari_oku(KOK / "data/sozluk/hakaret_kaliplari.txt")
    assert len(kaliplar) >= 20
    for k in kaliplar:
        assert k.count("[") == 1 and k.count("]") == 1, k


def test_diyalog_uret_eksik_flag_ve_kufur_ekleme():
    diyalog = {"siralar": [
        {"konusmaci": "TEMSILCI", "metin": "İyi günler, nasıl yardımcı olabilirim?"},
        {"konusmaci": "MUSTERI", "metin": "Üç gündür internetim çekmiyor."},
        {"konusmaci": "TEMSILCI", "metin": "Kontrol ediyorum."},
        {"konusmaci": "MUSTERI", "metin": "Tamam, bekliyorum."},
    ]}
    llm = sahte_llm(diyalog, {"internetim": {"flagler": [{"tur": "SIKAYET", "bas": 0, "bit": 3}]}})
    s = {"sektor": "internet", "konu": "kesinti", "musteri_tipi": "sinirli", "konusma_tarzi": "günlük",
         "sira_sayisi": 4, "flagler": ["SIKAYET", "IPTAL", "KUFUR"]}
    sonuc = diyalog_uret(llm, "m", "m", s, ["[Salak] sistem!"], random.Random(0))
    assert sonuc["eksik_flagler"] == ["IPTAL"]
    assert sonuc["kufur_eklendi"] is True
    musteri = sonuc["siralar"][1]  # tek şikâyetli sıra → küfür buraya eklenir
    assert musteri["metin"].endswith("Salak sistem!")
    assert {f["tur"] for f in musteri["flagler"]} == {"SIKAYET", "KUFUR"}
    assert sonuc["siralar"][0]["flagler"] == [] and sonuc["kisisel_veri"] is False


def test_kisisel_veri_kalibi():
    assert KISISEL_VERI.search("Eee... 123456789012")
    assert KISISEL_VERI.search("numaram 0532 123 45 67")
    assert not KISISEL_VERI.search("paketim 300 megabit, 12 gündür bekliyorum")


def test_numaralandirma_tokenize_ile_ayni():
    from prompts import numarala
    kel = [t[0] for t in tokenize("Hattımı kapatın, Telekom'un hizmeti kötü!")]
    assert numarala(kel) == "0:Hattımı 1:kapatın 2:, 3:Telekom'un 4:hizmeti 5:kötü 6:!"


def test_kekeleme_reddedilir():
    import pytest
    from uret import kekeleme_hatasi
    with pytest.raises(ValueError):
        kekeleme_hatasi([{"metin": "Mer... hem... internetim..."}, {"metin": "Buyurun."}])
    with pytest.raises(ValueError):  # çok sırada tek tek "..."
        kekeleme_hatasi([{"metin": "Peki..."}, {"metin": "Hmm..."}, {"metin": "Tamam."}, {"metin": "Evet."}])
    kekeleme_hatasi([{"metin": "Bilmiyorum... bakarsınız."}] + [{"metin": "Tamam."}] * 4)  # tek bir tane sorun değil
