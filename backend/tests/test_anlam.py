"""Anlamdan bul (K-031): tanımı olan özel türler, kelime listesinde olmayan söyleyişlerde de bulunur.
Gerçek GLiNER yerine sahte bir model kullanılır (gliner2 kurulu olmasa da çalışır)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from flagapi.anlam import AnlamBulucu, bilou_araligi, karar, olasiliklar, sicaklik_oku  # noqa: E402
from flagapi.stt import Kelime  # noqa: E402
from test_api import SR, SahteStt, bekle, istemci, ses_uret  # noqa: E402,F401


class _Sema:
    def __init__(self):
        self.gorevler = {}

    def classification(self, gorev, etiketler, **k):
        self.gorevler[gorev] = (dict(etiketler), k)
        return self


class SahteGliner:
    """'rakib' ya da 'taşı' geçen cümlede RAKIP_FIRMA'ya yüksek olasılık, diğerlerine düşük."""
    yuklenen: list[str] = []

    @classmethod
    def from_pretrained(cls, ad, **k):
        cls.yuklenen.append(ad)
        return cls()

    def create_schema(self):
        return _Sema()

    def _bir(self, metin, sema):
        etiketler, _ = sema.gorevler["tur"]
        out = []
        for t in etiketler:
            p = 0.95 if t != "HICBIRI" and ("rakib" in metin or "taşı" in metin) else 0.1
            out.append({"label": t, "confidence": p})
        return {"tur": out}

    def extract(self, metin, sema, include_confidence=False):
        return self._bir(metin, sema)

    def batch_extract(self, metinler, sema, batch_size=8, include_confidence=False):
        return [self._bir(m, sema) for m in metinler]


@pytest.fixture
def sahte_gliner(monkeypatch):
    m = types.ModuleType("gliner2")
    m.AutoExtractor = SahteGliner
    monkeypatch.setitem(sys.modules, "gliner2", m)
    SahteGliner.yuklenen = []
    return SahteGliner


def test_bilou_araligi():
    assert bilou_araligi(["O", "O", "O"]) == (0, 2)
    assert bilou_araligi(["O"]) == (0, 0)  # tek kelimelik cümle: tamamı
    assert bilou_araligi(["B-SIKAYET", "L-SIKAYET", "O", "O", "O"]) == (2, 4)
    assert bilou_araligi(["O", "U-IPTAL", "O"]) is None  # en uzun boş bölüm tek kelime
    assert bilou_araligi(["U-IPTAL"]) is None and bilou_araligi([]) is None
    # ipucu (odak) olan bölüm seçilir, en uzun değil: "hadi ya [ŞİKAYET] başka firmaya geçerim"
    et = ["O", "O", "O", "B-SIKAYET", "L-SIKAYET", "O", "O"]
    assert bilou_araligi(et) == (0, 2) and bilou_araligi(et, odak=[5]) == (5, 6)
    # ipucu başka türün içinde kalmışsa en yakın etiketsiz bölüm
    assert bilou_araligi(["O", "O", "O", "O", "B-IPTAL", "L-IPTAL", "O", "O"], odak=[5]) == (6, 7)


def test_olasiliklar_bicimleri():
    assert olasiliklar({"tur": [{"label": "A", "confidence": 0.8}]}) == {"A": 0.8}
    assert olasiliklar({"tur": [("A", 0.3)]}) == {"A": 0.3}
    assert olasiliklar({"tur": ["A"]}) == {"A": 1.0}
    assert olasiliklar({}) == {}


def test_karar_yaris_ve_ayri(tmp_path):
    # "hiçbiri" de yüksekse: ayrı yöntem flag verir, yarış vermez (gerçek çağrıdaki yanlış alarmın kaynağı)
    o = {"RAKIP": 0.8, "HICBIRI": 0.9}
    assert karar(o, ["RAKIP"], 0.7, "ayri") == {"RAKIP": 0.8}
    assert karar(o, ["RAKIP"], 0.7, "yaris") == {}
    # açık kazanan: yarışta tek tür, payı eşiği geçer
    r = karar({"RAKIP": 0.95, "KAMPANYA": 0.3, "HICBIRI": 0.05}, ["RAKIP", "KAMPANYA"], 0.7, "yaris")
    assert list(r) == ["RAKIP"] and r["RAKIP"] > 0.7
    # kararsız (iki tür başa baş): eşiği geçen yok
    assert karar({"A": 0.9, "B": 0.9, "HICBIRI": 0.1}, ["A", "B"], 0.7, "yaris") == {}
    # sıcaklık büyüdükçe paylar yumuşar
    assert karar({"A": 0.9, "HICBIRI": 0.3}, ["A"], 0.9, "yaris", 1.0) and not karar({"A": 0.9, "HICBIRI": 0.3}, ["A"], 0.9, "yaris", 5.0)
    assert karar({"A": 0.95, "B": 0.5}, ["A", "B"], 0.9) == {"A": 0.95}  # varsayılan: ayri
    (tmp_path / "calibration.json").write_text('{"classification": {"temperature": 1.7, "platt": {"a": 1}}}')
    assert sicaklik_oku(str(tmp_path)) == 1.7 and sicaklik_oku(str(tmp_path / "yok")) == 1.0


def test_bulucu_kapali_ve_esik(sahte_gliner):
    assert AnlamBulucu(None).bul(["x"], {"R": "r"}) == [{}]  # model verilmemiş: kapalı
    b = AnlamBulucu("sahte/model", esik=0.7, yontem="yaris")
    sonuc = b.bul(["rakibe gidiyorum", "fatura ne zaman"], {"RAKIP_FIRMA": "başka firmaya geçme"})
    assert list(sonuc[0]) == ["RAKIP_FIRMA"] and sonuc[0]["RAKIP_FIRMA"] > 0.9 and sonuc[1] == {}
    assert sahte_gliner.yuklenen == ["sahte/model"]
    b.bul(["rakip"], {"RAKIP_FIRMA": "x"})
    assert sahte_gliner.yuklenen == ["sahte/model"]  # bir kez yüklenir


def test_bulucu_paket_yoksa_kapanir(monkeypatch):
    monkeypatch.setitem(sys.modules, "gliner2", None)  # içe aktarma hatası
    b = AnlamBulucu("sahte/model")
    assert b.acik and b.bul(["rakibe gidiyorum"], {"R": "r"}) == [{}] and not b.acik


class AnlamStt(SahteStt):
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        metin = {1: "artık rakibinize gidiyorum", 2: "rakip firmaların teklifleri", 3: "faturam ne zaman gelir"}
        kel = metin.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_anlamdan_bul_analizde(istemci, sahte_gliner):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])  # müşteri, temsilci, müşteri
    with istemci(stt=AnlamStt(), anlam="sahte/model") as c:
        assert c.get("/api/saglik").json()["anlam"] is True
        t = c.post("/api/flag-turleri", json={"ad": "Rakip firma",
                                              "tanim": "Müşteri başka bir firmaya geçmekten söz ediyor"}).json()
        assert t["tanim"].startswith("Müşteri başka")
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = [f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]
        # yalnız müşteri cümlesi (temsilcideki "rakip firmaların" aranmaz: tür müşteride)
        assert [(f["metin"], f["konusmaci"], f["model_surumu"]) for f in flagler] == \
            [("artık rakibinize gidiyorum", "MUSTERI", "anlam")]
        assert flagler[0]["guven"] > 0.9
        ara = c.get("/api/ara", params={"kaynak": "anlam"}).json()
        assert ara["toplam"] == 1 and ara["sonuclar"][0]["kaynak"] == "anlam"
        assert ara["sonuclar"][0]["cumle"] == "artık rakibinize gidiyorum"  # cümlenin tamamı (bağlam)
        assert c.get("/api/ara", params={"kaynak": "model", "tur": "RAKIP_FIRMA"}).json()["toplam"] == 0

        # hariç ifadesi anlam flag'ini de engeller; tanım silinince anlam aranmaz
        assert c.post("/api/listeler", json={"tur": "RAKIP_FIRMA", "tip": "haric", "ifade": "rakibinize"}).status_code == 201
        d = c.post(f"/api/calls/{r['cagri_id']}/flagle").json()
        assert d["kalkan"] == 1
        c.delete("/api/listeler/1")
        assert c.patch("/api/flag-turleri/RAKIP_FIRMA", json={"tanim": ""}).json()["tanim"] is None
        c.post(f"/api/calls/{r['cagri_id']}/flagle")
        assert not [f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]


def test_anlam_kapaliyken_tanim_etkisiz(istemci, sahte_gliner):
    wav = ses_uret([(0, 0.5, 1.0)])
    with istemci(stt=AnlamStt()) as c:  # ANLAM_MODELI yok
        assert c.get("/api/saglik").json()["anlam"] is False
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme"})
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        assert not [f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]
        assert sahte_gliner.yuklenen == []


def test_ipucu_coz_ve_yaz():
    from flagapi.listeler import ipucu_coz, ipucu_yaz

    assert ipucu_coz("Başka, rakip firma; geçme\n başka") == [[("baska",), ("rakip", "firma"), ("gecme",)]]
    assert ipucu_coz("başka, diğer + geç; git +") == [[("baska",), ("diger",)], [("gec",), ("git",)]]
    assert ipucu_yaz(" başka ,rakip  firma;; ") == "başka, rakip firma" and ipucu_yaz("  ") is None
    assert ipucu_yaz("başka,diğer+ geç ; git") == "başka, diğer + geç, git"


def test_ipucu_gruplari():
    from flagapi.listeler import ipucu_bul, ipucu_coz

    g = ipucu_coz("başka, rakip, diğer, farklı + geç, git, gid, taşı, ayrıl, vazgeç, çalış")
    # doğru: ikisi birden
    assert ipucu_bul(g, "ben başka bir firmaya geçeceğim".split()) == [1, 4]
    assert ipucu_bul(g, "gidiyorum başka firmaya".split()) == [0, 1]
    # yanlışlar (16.12 elle kontrol): yalnız bir grup geçiyor
    for c in ["vodafone diğer operatörler bak hemen babamı arıyorum", "yahya geçmeyen cabbız bunu zor",
              "geçmesi lazım bence", "her seferinde farklı bir departmana aktarıyorsunuz",
              "bir başka arkadaşınıza devredersiniz"]:
        assert ipucu_bul(g, c.split()) == [], c


def test_oyarak_yerlestir():
    from flagapi.anlam import oyarak_yerlestir

    # İPTAL "başka firmaya geçeceğim iptal edin" → RAKIP "başka firmaya geçeceğim", İPTAL "iptal edin"
    et = ["O", "B-IPTAL", "I-IPTAL", "I-IPTAL", "I-IPTAL", "L-IPTAL"]
    assert oyarak_yerlestir(et, 1, 3, "R") == ["O", "B-R", "I-R", "L-R", "B-IPTAL", "L-IPTAL"]
    # İPTAL tamamen aralığın içinde: o tür kaybolurdu → None (flag yanına konur)
    assert oyarak_yerlestir(["O", "B-IPTAL", "L-IPTAL", "O"], 1, 2, "R") is None
    # aralık etiketsiz: doğrudan
    assert oyarak_yerlestir(["O", "O", "O"], 0, 1, "R") == ["B-R", "L-R", "O"]
    # iki yandan kalan parça (tek kelime → U)
    assert oyarak_yerlestir(["B-S", "I-S", "L-S"], 1, 1, "R") == ["U-S", "U-R", "U-S"]


class IpucuStt(SahteStt):
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        metin = {1: "artık rakibinize gidiyorum", 3: "rakibim yok taşınıyorum başka şehre"}
        kel = metin.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_ipucu_olmayan_cumlede_anlam_flag_yok(istemci, sahte_gliner):
    # sahte model iki cümleye de yüksek olasılık verir; ipucu "başka" yalnız ikincisinde geçer
    wav = ses_uret([(0, 0.5, 1.0), (0, 3.5, 3.0)])
    with istemci(stt=IpucuStt(), anlam="sahte/model") as c:
        t = c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme",
                                              "ipucu": "başka , öbür;diğer"}).json()
        assert t["ipucu"] == "başka, öbür, diğer"
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        metinler = [f["metin"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]
        assert metinler == ["rakibim yok taşınıyorum başka şehre"]
        # ipucu kaldırılınca iki cümle de flag'lenir
        assert c.patch("/api/flag-turleri/RAKIP_FIRMA", json={"ipucu": ""}).json()["ipucu"] is None
        c.post(f"/api/calls/{r['cagri_id']}/flagle")
        assert len([f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]) == 2


class OymaStt(SahteStt):
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        # "rakibe ... taşı" İPTAL kalıbının ("aboneliğimi iptal edin") yanında; ipucu iki grup
        metin = {1: "hadi ya rakibe taşınıyorum aboneliğimi iptal edin"}
        kel = metin.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_anlam_flag_ipucu_bolumune_konur_iptal_bolunur(istemci, sahte_gliner, monkeypatch):
    from test_api import SahteFlag

    # sahte model "rakibe taşınıyorum aboneliğimi iptal edin" bölümünün tamamını İPTAL sanıyor
    monkeypatch.setitem(SahteFlag.KALIP, ("rakibe", "taşınıyorum", "aboneliğimi", "iptal", "edin"), "IPTAL")
    wav = ses_uret([(0, 0.5, 1.0)])
    with istemci(stt=OymaStt(), anlam="sahte/model") as c:
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme",
                                          "ipucu": "rakib, başka + taşı, geç"})
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        f = {x["tur"]: x["metin"] for x in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert f == {"RAKIP_FIRMA": "rakibe taşınıyorum", "IPTAL": "aboneliğimi iptal edin"}



def test_tek_ipucu_kelimesi_baska_flagin_icindeyse_oyulmaz(istemci, sahte_gliner, monkeypatch):
    """22.12 ölçümü: "[İADE paramı geri verin]" içinden tek kelime ("paramı") Fatura itirazına oyuluyordu; İADE
    kesiliyor, flag anlamsız kalıyordu. Tek ipucu kelimesi başka flag'in içindeyse tür bu cümleye konmaz."""
    from test_api import SahteFlag

    monkeypatch.setitem(SahteFlag.KALIP, ("rakibe", "taşınıyorum", "aboneliğimi", "iptal", "edin"), "IPTAL")
    wav = ses_uret([(0, 0.5, 1.0)])
    with istemci(stt=OymaStt(), anlam="sahte/model") as c:
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme", "ipucu": "rakib"})
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        f = {x["tur"]: x["metin"] for x in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert f == {"IPTAL": "rakibe taşınıyorum aboneliğimi iptal edin"}

def test_ipucu_oner():
    from flagapi.listeler import ipucu_kapsami, ipucu_oner

    # 16.12 gerçek liste (15 ifade): genel kelimeler (sizden, devam, istem, etme, alır) önerilmez
    liste = ["başka bir firmaya", "başka bir firmaya geçeceğim", "başka firmaya", "başka firmaya geçeceğim",
             "başka yerden alırım", "başka şirkete geçeceğim", "bir daha sizden almam", "numaramı taşımak istiyorum",
             "numaramı taşıyacağım", "operatör değiştireceğim", "rakip firmaya geçeceğim", "rakiplere geçeceğim",
             "sizinle devam etmeyeceğim", "X firması daha ucuz", "başka operatöre geçeceğim"]
    # iki grup ("… + geç, taşı") fiilsiz ifadeleri dışarıda bırakırdı → tek grup; genel ifade ("devam") kapsanmaz
    oneri = ipucu_oner(liste)
    assert oneri.startswith("başka, firma, numara, operat, rakip") and "+" not in oneri and "devam" not in oneri
    assert ipucu_kapsami(oneri, liste) == 14
    # iki grup her ifadeyi kapsıyorsa dar olan iki grup kalır
    assert ipucu_oner(["başka firmaya geçeceğim", "rakip firmaya geçeceğim"]) == "firma + geç"
    # 16.12 hata: "dava + ver" listenin hiçbir ifadesine uymuyordu
    hukuk = ["avukatıma vereceğim", "mahkemeye vereceğim", "dava açacağım", "size dava açarım",
             "tüketici hakem heyetine başvuracağım", "savcılığa şikayet edeceğim"]
    assert ipucu_kapsami(ipucu_oner(hukuk), hukuk) == len(hukuk)
    tesekkur = ["çok teşekkür ederim", "teşekkürler", "sağ olun", "çok sağ olun yardımınız için"]
    assert ipucu_kapsami(ipucu_oner(tesekkur), tesekkur) == len(tesekkur)
    assert ipucu_oner([], "Müşteri kampanyadan yararlanmak istiyor").startswith("kampan")
    assert ipucu_oner([], None) is None


def test_onizle_ve_oneri_ve_tur_esigi(istemci, sahte_gliner):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])
    with istemci(stt=AnlamStt(), anlam="sahte/model") as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        # kaydetmeden önizleme: tür yok, yalnız tanım + ipucu
        o = c.post("/api/anlam/onizle", json={"tanim": "başka firmaya geçme", "ipucu": "rakib, rakip"}).json()
        assert o["taranan_cagri"] == 1 and o["taranan_cumle"] == 2  # temsilci cümlesi aranmaz (MUSTERI)
        assert o["ipucuna_uyan"] == 1 and o["bulunan"] == 1 and o["cagri"] == 1
        ilk = o["ornekler"][0]
        assert ilk["cumle"] == "artık rakibinize gidiyorum" and ilk["odak"] == [1] and ilk["bulunur"]
        assert o["dagilim"]["0.95"] == 1 and o["dagilim"]["0.5"] == 1
        o2 = c.post("/api/anlam/onizle", json={"tanim": "başka firmaya geçme", "esik": 0.97}).json()
        assert o2["bulunan"] == 0 and o2["puanlanan"] == 2 and o2["ornekler"][0]["bulunur"] is False
        # ipucusuz bakınca modelin ilgili bulduğu cümlelerden dinamik ipucu önerisi; ipucu verilince öneri yok
        assert o2["ipucu_onerisi"]["oneri"] and o2["ipucu_onerisi"]["kapsanan"] == o2["ipucu_onerisi"]["ilgili"] >= 1
        assert o["ipucu_onerisi"] is None

        # tür + kelime listesi → ipucu önerisi; türe özel eşik
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme", "anlam_esik": 0.97})
        c.post("/api/listeler", json={"tur": "RAKIP_FIRMA", "ifade": "başka firmaya geçeceğim"})
        assert c.get("/api/flag-turleri/RAKIP_FIRMA/ipucu-oner").json() == {
            "oneri": "başka, firma + geç", "ifade_sayisi": 1, "kapsanan": 1}
        c.post(f"/api/calls/{r['cagri_id']}/flagle")
        assert not [f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["tur"] == "RAKIP_FIRMA"]
        assert c.patch("/api/flag-turleri/RAKIP_FIRMA", json={"anlam_esik": 0}).json()["anlam_esik"] is None
        c.post(f"/api/calls/{r['cagri_id']}/flagle")
        assert [f["metin"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()
                if f["tur"] == "RAKIP_FIRMA"] == ["artık rakibinize gidiyorum"]


def test_onizle_kapaliyken_409(istemci):
    with istemci() as c:
        assert c.post("/api/anlam/onizle", json={"tanim": "başka firmaya geçme"}).status_code == 409


def test_anlam_isinma_yalniz_tanim_varsa(istemci, sahte_gliner):
    """Açılışta anlam modeli arka planda yüklenir; ama yalnız tanımlı özel tür varsa (yoksa bellek harcanmaz)."""
    with istemci(stt=AnlamStt(), anlam="sahte/model") as c:
        isleyici = c.app.state.isleyici
        isleyici.anlam._model = None  # açılıştaki ısınmayı sıfırla (o sırada tanım yoktu: yüklememeliydi)
        assert isleyici.anlam_isit() is None  # tanım yok
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "Müşteri başka bir firmaya geçmekten söz ediyor"})
        t = isleyici.anlam_isit()
        assert t is not None
        t.join(5)
        assert isleyici.anlam._model is not None


def test_ipucu_veriden():
    """Dinamik öneri: ilgili cümlelerde sık, genelde seyrek kökler; ilgili cümlelerin hepsini kapsar."""
    from flagapi.listeler import ipucu_veriden

    ilgili = ["bu ay faturam çok yüksek geldi", "faturamda bilmediğim bir ücret var", "fazladan ücret almışsınız",
              "hesabımdan izinsiz para çekilmiş", "neden bu kadar para kesildi", "faturama itiraz ediyorum"]
    diger = ["internetim çekmiyor", "kargom gelmedi", "teşekkür ederim", "iyi günler", "şifremi unuttum"] * 6
    r = ipucu_veriden(ilgili, ilgili + diger)
    assert r["oneri"] == "fatura, para, ücret" and r["kapsanan"] == 6 and r["diger_uyan"] == 0
    assert ipucu_veriden([], diger) is None
