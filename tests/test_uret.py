"""uret.py'nin LLM olmadan (sahte LLM ile) testi."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from bilou import bilou_cevir, tokenize  # noqa: E402
from uret import KISISEL_VERI, diyalog_uret, kaliplari_oku, kufur_ekle, sira_etiketle  # noqa: E402

KOK = Path(__file__).parent.parent


def sahte_llm(diyalog: dict, etiketler: dict[str, dict]):
    """Diyalog isteğine sabit diyalog; toplu etiket isteğinde her [n] cümle için metne göre sabit cevap."""
    import re as _re

    cagrilar = []

    def cagir(sistem, mesajlar, sema, model):
        cagrilar.append(sema)
        if "cumleler" in sema["properties"]:
            son = mesajlar[-1]["content"]
            parcalar = _re.split(r"^\[(\d+)\] ", son, flags=_re.M)[1:]
            cevap = []
            for no, govde in zip(parcalar[0::2], parcalar[1::2]):
                bulunan = next((c for a, c in etiketler.items() if a in govde), {"flagler": []})
                cevap.append({"no": int(no), **bulunan})
            return {"cumleler": cevap}
        return diyalog
    cagir.cagrilar = cagrilar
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


def test_diyalog_iki_istekte_uretilir():
    diyalog = {"siralar": [
        {"konusmaci": "TEMSILCI", "metin": "Buyurun."},
        {"konusmaci": "MUSTERI", "metin": "Üç gündür internetim çekmiyor."},
        {"konusmaci": "TEMSILCI", "metin": "Bakıyorum."},
        {"konusmaci": "MUSTERI", "metin": "Aboneliğimi iptal edin."},
        {"konusmaci": "MUSTERI", "metin": "Teşekkürler."},
    ]}
    llm = sahte_llm(diyalog, {"internetim": {"flagler": [{"tur": "SIKAYET", "bas": 0, "bit": 3}]},
                              "Aboneliğimi": {"flagler": [{"tur": "IPTAL", "bas": 0, "bit": 2}]}})
    s = {"sektor": "x", "konu": "y", "musteri_tipi": "z", "konusma_tarzi": "t", "sira_sayisi": 5,
         "flagler": ["SIKAYET", "IPTAL"]}
    sonuc = diyalog_uret(llm, "m", "m", s, [], random.Random(0))
    assert len(llm.cagrilar) == 2  # 1 diyalog + 1 toplu etiket (eskiden müşteri sırası başına 1)
    assert [x["flagler"][0]["tur"] if x["flagler"] else None for x in sonuc["siralar"]] == \
        [None, "SIKAYET", None, "IPTAL", None]
    assert sonuc["eksik_flagler"] == []


def test_toplu_cevapta_eksik_cumle_hata_verir():
    import pytest
    from uret import toplu_etiketle

    def eksik_llm(sistem, mesajlar, sema, model):
        return {"cumleler": [{"no": 1, "flagler": []}]}  # 2. cümleyi atladı

    with pytest.raises(ValueError, match="eksik"):
        toplu_etiketle(eksik_llm, "m", [(None, "birinci cümle"), (None, "ikinci cümle")])


def test_gunluk_kota_hemen_durdurur():
    import pytest
    from uret import GunlukKotaDoldu, tekrarla
    sayac = []

    def kota():
        sayac.append(1)
        raise RuntimeError("Error code: 429 - Quota exceeded for metric: GenerateRequestsPerDayPerProjectPerModel")

    with pytest.raises(GunlukKotaDoldu):
        tekrarla(kota)
    assert len(sayac) == 1  # dakikalık sınır gibi bekleyip tekrar denemez


def test_cift_kontrol_kaymis_numarayi_duzeltir_uydurmayi_atar():
    from uret import flagleri_dogrula
    kel = [t[0] for t in tokenize("Renkler çok alakasız, hiçbir renk uyumlu değil ama 1 TL ekledim ona göre")]
    gecerli, gecersiz = flagleri_dogrula(kel, [
        {"tur": "SIKAYET", "bas": 12, "bit": 15, "metin": "hiçbir renk uyumlu değil"},   # numara kaymış
        {"tur": "SIKAYET", "bas": 0, "bit": 2, "metin": "Renkler çok alakasız"},         # doğru
        {"tur": "KUFUR", "bas": 5, "bit": 5, "metin": "berbat"},                         # cümlede yok
    ])
    assert [g["metin"] for g in gecerli] == ["hiçbir renk uyumlu değil", "Renkler çok alakasız"]
    assert gecersiz == 1
