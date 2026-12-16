"""Olumsuzluk filtresi (src/olumsuzluk.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from olumsuzluk import filtrele, sorun_yok_araliklari  # noqa: E402


def et(n: int, bas: int, bit: int, tur: str) -> list[str]:
    e = ["O"] * n
    if bas == bit:
        e[bas] = f"U-{tur}"
    else:
        e[bas], e[bit] = f"B-{tur}", f"L-{tur}"
        for i in range(bas + 1, bit):
            e[i] = f"I-{tur}"
    return e


def kalkar(cumle: str, bas: int, bit: int, tur: str) -> bool:
    w = cumle.split()
    return bool(filtrele(w, et(len(w), bas, bit, tur))[1])


def test_niyet_olumsuzu_kalkar():
    assert kalkar("iptal etmek istemiyorum sadece bilgi almak için aradım", 0, 1, "IPTAL")
    assert kalkar("merak etmeyin iptal etmeyeceğim", 2, 3, "IPTAL")
    assert kalkar("iptal etmeyin lütfen", 0, 1, "IPTAL")
    assert kalkar("iade talebim yok", 0, 0, "IADE")
    assert kalkar("aboneliğimden vazgeçecek değilim", 0, 1, "IPTAL")
    assert kalkar("iptal değil adres değişikliği istiyorum", 0, 0, "IPTAL")
    assert kalkar("sözleşmeyi feshetmek aklımdan bile geçmedi", 0, 1, "IPTAL")


def test_gercek_flag_kalmaz_degil_kalir():
    assert not kalkar("aboneliğimi neden hala iptal etmediniz", 3, 4, "IPTAL")
    assert not kalkar("param iade edilmedi", 0, 2, "IADE")
    assert not kalkar("aboneliğimi iptal etmek istiyorum", 0, 3, "IPTAL")
    assert not kalkar("hattımı iptal edemiyorum", 0, 2, "IPTAL")  # yapamama: hem şikâyet hem iptal isteği
    # bağlaçtan sonraki olumsuzluk başka işe ait
    assert not kalkar("iptal etmek istiyorum ama beklemek istemiyorum", 0, 2, "IPTAL")
    # olumlu ricadan sonraki "istemiyorum" nesneye ait ("bu paketi istemiyorum")
    assert not kalkar("bu paketi iptal edin istemiyorum", 2, 3, "IPTAL")
    # zayıf işaret uzaktaysa (başka fiil) bakılmaz
    assert not kalkar("aboneliğimi iptal edin bir daha aramayın", 0, 2, "IPTAL")
    assert not kalkar("tamam iptal edelim", 1, 2, "IPTAL")


def test_sikayet_yalniz_acik_sorun_yok_kalibi():
    assert kalkar("kargo zamanında geldi bir problem olmadı", 3, 5, "SIKAYET")
    assert kalkar("şikayetçi değilim", 0, 1, "SIKAYET")
    assert kalkar("ürün sorunsuz çalışıyor", 1, 2, "SIKAYET")
    assert not kalkar("internetim iki gündür çalışmıyor", 0, 3, "SIKAYET")
    assert not kalkar("sorunum hala çözülmedi", 0, 2, "SIKAYET")
    assert not kalkar("sorunu çözen yok", 0, 2, "SIKAYET")  # "çözen" dolgu değil
    # yanında gerçek şikâyet olan uzun flag korunur
    assert not kalkar("hiçbir sorun yok dedim ama internet üç gündür kopuyor", 0, 8, "SIKAYET")
    assert sorun_yok_araliklari(["hiç", "bir", "sıkıntı", "yaşamadım"]) == [(0, 3)]


def test_diger_turlere_ve_buyuk_harfe():
    w = "lan iptal etmek istemiyorum".split()
    e = ["U-KUFUR", "B-IPTAL", "I-IPTAL", "L-IPTAL"]
    yeni, kalkan = filtrele(w, e)
    assert yeni == ["U-KUFUR", "O", "O", "O"] and kalkan == [(1, 3, "IPTAL")]
    assert kalkar("İptal Etmeyeceğim", 0, 1, "IPTAL")


def test_devam_etmeyi_olumsuzlamak_iptal_niyetidir():
    """16.12: ilk sürüm bunları siliyordu (test2'de 7 gerçek İPTAL). Olumsuzluk iptalin değil devamın olumsuzu."""
    assert not kalkar("bir daha asla alışveriş yapmam", 0, 4, "IPTAL")
    assert not kalkar("ben bu iki paralık hizmeti bir daha istemiyorum aboneliği kapatın", 0, 9, "IPTAL")
    assert not kalkar("bir daha bu firmadan hizmet almayacağım", 0, 5, "IPTAL")
    assert not kalkar("sizinle ilgili kalmayacağım hemen kapatın", 0, 4, "IPTAL")
    assert not kalkar("sözleşmeyi sonlandırın artık ödeme çekmeyin", 0, 4, "IPTAL")
    assert not kalkar("devam etmek istemiyorum", 0, 2, "IPTAL")
    assert kalkar("iade talebinde bulunmadım", 0, 2, "IADE")
    assert kalkar("ben hattı kapatın demedim", 1, 3, "IPTAL")
    assert kalkar("ürünü geri vermek gibi bir niyetim yok", 0, 2, "IADE")
