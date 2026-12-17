"""kural_v8_duzelt: yalnız müşterinin kendi bekleyen talebi çevrilir (17.12 ikinci sürüm; örnekler ilk sürümün
yanlış çevirdiği gerçek eğitim cümlelerinden)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kural_v8_duzelt import duzelt  # noqa: E402


def _sik(metin: str) -> dict:
    k = metin.split()
    return {"tokenler": k, "etiketler": ["U-SIKAYET"] if len(k) == 1 else
            ["B-SIKAYET"] + ["I-SIKAYET"] * (len(k) - 2) + ["L-SIKAYET"]}


def _turler(metin: str) -> list[str]:
    s, _ = duzelt(_sik(metin))
    return [e.split("-")[1] if e != "O" else "O" for e in s["etiketler"]]


def test_isim_obegi_yalniz_talep_ayrilir():
    assert _turler("iade talebime hala dönüş yapılmadı") == ["IADE", "IADE"] + ["SIKAYET"] * 3
    assert _turler("İletişim numaraları yok , iademi yapmıyorlar") == ["SIKAYET"] * 4 + ["IADE", "SIKAYET"]
    assert _turler("bakın iptal başvurum aylardır bekliyor") == ["SIKAYET", "IPTAL", "IPTAL", "SIKAYET", "SIKAYET"]
    s, _ = duzelt(_sik("geçen seferki iadem hala yatmadı"))
    assert s["etiketler"] == ["B-SIKAYET", "L-SIKAYET", "U-IADE", "B-SIKAYET", "L-SIKAYET"]


def test_firmanin_yapmadigi_fiil_tamami():
    assert set(_turler("kaç gün oldu hâlâ depozito ücretimi kartıma iade etmediniz")) == {"IADE"}
    assert set(_turler("çekilen tutar hesabıma iade edilmedi")) == {"IADE"}
    assert set(_turler("neden hala iptal etmediniz")) == {"IPTAL"}
    assert set(_turler("hattımı kapatmadınız ve hala fatura geliyor")) == {"IPTAL"}
    assert set(_turler("fazla ücreti geri ödemediniz")) == {"IADE"}
    assert set(_turler("ücretimin iadesi yapılmazsa yasal haklarımı arayacağım")) == {"IADE"}


def test_ilk_surumun_yanlis_cevirdikleri_sikayet_kalir():
    for m in ("Ben iade ile uğraşmak istemiyorum , ayrıca stokta ürünün kalmadığını söylüyorsunuz",
              "dün de iade ettim ama hâlâ ses yok kimseden",
              "İade süreciyle uğraşmaktan bıktım usandım",
              "Havale yaparken üç saniye sürüyor ama iadeye gelince üç gün",
              "hastanenizin bu sıra ve iade süreçleri konusundaki kusursuz işleyişine hayran kalmamak elde değil",
              "ya sefer iptal etmekte ya da 1 2 saate varan geç kalkışlar yapmaktadır",
              "Geçen hafta uçuşum iptal edildiğinde temsilciniz söz verdi ama ne arayan oldu",
              "benimki iki saat sonra iptal edildi",
              "Bugün kendi kendine iade edilmiş",
              "nombi'den aldığım çay makinesi için iade ettim satıcı iadeyi reddettim",
              "iade politikanız berbat", "iptal ücreti çok yüksek", "modem sürekli kapanıyor",
              # ikinci sürümün ilk denemesinde yanlış çevrilenler (17.12)
              "talimatın iptal edilmesini müşteri temsilcisine izah ettiğim halde savunmaya geçtiler",
              "alt tarafı bir iade işlemi yapılacak ama her seferinde beni yoruyorsunuz",
              "geçen ay bilet iptal işlemim sırasında çok büyük sorun yaşadım",
              "iptal etmeniz gerekiyordu diyorlar"):
        assert set(_turler(m)) == {"SIKAYET"}, m


def test_baska_turlere_dokunmaz():
    s = {"tokenler": ["iptal", "edin"], "etiketler": ["B-IPTAL", "L-IPTAL"]}
    assert duzelt(s)[0] is s
