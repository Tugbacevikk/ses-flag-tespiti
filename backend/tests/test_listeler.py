"""Arayüzden yönetilen kelime listeleri ve özel flag türleri (yeniden eğitim gerekmez)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from flagapi.isleme import aranan_turler  # noqa: E402
from flagapi.listeler import Katman, ifade_bul, ifade_normal, tur_kodu  # noqa: E402
from flagapi.stt import Kelime  # noqa: E402
from test_api import SR, SahteStt, bekle, istemci, ses_uret  # noqa: E402,F401  (istemci: pytest fikstürü)


def test_ifade_normal_ve_tur_kodu():
    assert ifade_normal("  Aboneliğimi   DONDURUN! ") == "aboneligimi dondurun"
    assert tur_kodu("Rakip firma") == "RAKIP_FIRMA"
    assert tur_kodu("Kampanya sorusu (yeni)") == "KAMPANYA_SORUSU"
    assert tur_kodu("1. öncelik") == "T_1_ONCELIK"
    assert len(tur_kodu("çok çok çok uzun bir flag türü adı")) <= 16


def test_ifade_bul_ekler_ve_kisa_kelimeler():
    ifadeler = [("kampanya",), ("var",), ("baska", "firma")]
    k = "kampanyanız var mı yoksa başka firmaya mı gideyim varsayalım".split()
    assert ifade_bul(ifadeler, k) == [(0, 0, 0), (1, 1, 1), (4, 5, 2)]  # "varsayalım" kısa kökle eşleşmez
    assert ifade_bul([("iptal", "etmeyin")], "lütfen İPTAL etmeyin!".split()) == [(1, 2, 0)]


def test_katman_ekler_haric_tutar_model_etiketine_dokunmaz():
    kat = Katman(ara={"RAKIP": [("x", "firmasi")], "IPTAL": [("dondurun",)]},
                 haric={"KUFUR": [("salakoglu", "sut")], "IPTAL": [("iptal", "etmeyin")]})
    kel = "x firması daha ucuz salakoğlu süt aldım iptal etmeyin dondurun".split()
    et = ["O", "O", "O", "O", "U-KUFUR", "O", "O", "B-IPTAL", "L-IPTAL", "O"]
    yeni, eklenen, kalkan = kat.uygula(kel, et)
    assert yeni == ["B-RAKIP", "L-RAKIP", "O", "O", "O", "O", "O", "O", "O", "U-IPTAL"]
    assert eklenen == {0, 1, 9} and kalkan == {4, 7, 8}
    # model zaten flag vermişse liste o kelimeye ekleme yapmaz
    yeni, eklenen, _ = Katman(ara={"RAKIP": [("x",)]}).uygula(["x", "kötü"], ["B-SIKAYET", "L-SIKAYET"])
    assert yeni == ["B-SIKAYET", "L-SIKAYET"] and not eklenen


def test_ozel_turun_konusmacisi():
    ozel = {"RAKIP": "MUSTERI", "TEMSILCI_SOZU": "TEMSILCI", "KAMPANYA": "HEPSI"}
    assert aranan_turler("TEMSILCI", 1, ozel) == {"KUFUR", "TEMSILCI_SOZU", "KAMPANYA"}
    musteri = aranan_turler("MUSTERI", 0, ozel)
    assert "RAKIP" in musteri and "KAMPANYA" in musteri and "TEMSILCI_SOZU" not in musteri and "IPTAL" in musteri
    assert aranan_turler("MUSTERI", 0, {"RAKIP": "MUSTERI"}) is None  # hepsi
    assert aranan_turler("SISTEM", None, ozel) == set()


class ListeStt(SahteStt):
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        metin = {1: "x firması daha ucuz veriyor", 2: "kampanyamız var efendim", 3: "abonelik iptal etmeyin lütfen"}
        kel = metin.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_arayuzden_tur_ve_liste_analize_uygulanir(istemci):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])  # müşteri, temsilci, müşteri
    with istemci(stt=ListeStt()) as c:
        # özel tür + ifadeler (yeniden başlatma yok)
        t = c.post("/api/flag-turleri", json={"ad": "Rakip firma", "renk": "#7c3aed"}).json()
        assert t["kod"] == "RAKIP_FIRMA" and t["kimde"] == "MUSTERI" and not t["yerlesik"]
        k = c.post("/api/flag-turleri", json={"ad": "Kampanya", "kimde": "TEMSILCI"}).json()
        assert c.post("/api/listeler", json={"tur": "RAKIP_FIRMA", "ifade": "X firması"}).status_code == 201
        assert c.post("/api/listeler", json={"tur": "RAKIP_FIRMA", "ifade": "x  FİRMASI"}).status_code == 409
        assert c.post("/api/listeler", json={"tur": k["kod"], "ifade": "kampanya"}).status_code == 201
        assert c.post("/api/listeler", json={"tur": "IPTAL", "tip": "ara", "ifade": "iptal etmeyin"}).status_code == 201
        assert c.post("/api/listeler", json={"tur": "IPTAL", "tip": "haric", "ifade": "iptal etmeyin"}).status_code == 201
        assert c.post("/api/listeler", json={"tur": "YOK_BOYLE", "ifade": "abc"}).status_code == 422
        turler = {x["kod"]: x for x in c.get("/api/flag-turleri").json()}
        assert set(turler) >= {"SIKAYET", "IPTAL", "KUFUR", "IADE", "RAKIP_FIRMA", "KAMPANYA"}
        assert turler["IPTAL"]["ara"] == 1 and turler["IPTAL"]["haric"] == 1

        r = c.post("/api/calls", files={"dosya": ("l.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = {(f["tur"], f["metin"], f["konusmaci"], f["model_surumu"])
                   for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        # hariç listesi kazanır: "iptal etmeyin" ne listeden eklenir ne kalır
        assert flagler == {("RAKIP_FIRMA", "x firması", "MUSTERI", "liste"),
                           ("KAMPANYA", "kampanyamız", "TEMSILCI", "liste")}
        ara = c.get("/api/ara", params={"tur": "RAKIP_FIRMA"}).json()
        assert ara["toplam"] == 1 and ara["sonuclar"][0]["kaynak"] == "liste"
        assert "RAKIP_FIRMA" in c.get("/api/reports/summary").json()["turler"]

        # tür silinip listeler eski çağrılara uygulanınca flag kalkar
        assert c.delete("/api/flag-turleri/RAKIP_FIRMA").status_code == 200
        assert c.delete("/api/flag-turleri/IPTAL").status_code == 422
        assert c.post("/api/listeler/uygula").status_code == 202
        son = time.time() + 20
        while c.get("/api/listeler/uygula").json()["durum"] == "calisiyor" and time.time() < son:
            time.sleep(0.05)
        d = c.get("/api/listeler/uygula").json()
        assert d["durum"] == "bitti" and d["toplam"] == 1 and d["kalkan"] == 1
        turler2 = {f["tur"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert turler2 == {"KAMPANYA"}


def test_incelenmis_cagriya_toplu_uygulama_dokunmaz(istemci):
    wav = ses_uret([(0, 0.5, 1.0)])
    with istemci(stt=ListeStt()) as c:
        r = c.post("/api/calls", files={"dosya": ("i.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        c.post(f"/api/calls/{r['cagri_id']}/duzelt", json={"islem": "flag_dogru", "sira_no": 0, "kelime_bas": 0,
                                                            "kelime_bit": 0})
        c.post("/api/flag-turleri", json={"ad": "Rakip"})
        c.post("/api/listeler", json={"tur": "RAKIP", "ifade": "ucuz"})
        d = c.post("/api/listeler/uygula").json()
        assert d["toplam"] == 0 and d["atlanan_incelenmis"] == 1
        assert d["atlananlar"] == [{"cagri_id": r["cagri_id"], "dosya": "i.wav"}]


def test_liste_yazma_yalniz_yonetici(istemci):
    c = istemci(anahtar="yonetici-anahtar", okur="okur-anahtar")
    okur, yon = {"X-API-Key": "okur-anahtar"}, {"X-API-Key": "yonetici-anahtar"}
    assert c.get("/api/flag-turleri", headers=okur).status_code == 200
    assert c.post("/api/flag-turleri", json={"ad": "Rakip"}, headers=okur).status_code == 403
    assert c.post("/api/flag-turleri", json={"ad": "Rakip"}, headers=yon).status_code == 201
    assert c.post("/api/listeler", json={"tur": "RAKIP", "ifade": "x"}, headers=yon).status_code == 422  # çok kısa
    assert c.post("/api/listeler", json={"tur": "RAKIP", "ifade": "x firma"}, headers=okur).status_code == 403


class TemsilciStt(SahteStt):
    """Temsilci satırında modelin (sahte) İPTAL dediği kelime; liste "temsilcide de" aranan özel türle bulmalı."""
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        metin = {1: "merhaba", 2: "iptal onayınızınızı ile göndereceğim"}
        kel = metin.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_temsilcide_gizli_model_etiketi_listeyi_engellemez(istemci):
    from test_api import SahteFlag

    class IptalDiyen(SahteFlag):
        KALIP = {("iptal", "onayınızınızı"): "IPTAL"}

    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0)])  # müşteri, temsilci
    with istemci(stt=TemsilciStt(), flag=IptalDiyen()) as c:  # model temsilci satırında İPTAL der (gizlenir)
        c.post("/api/flag-turleri", json={"ad": "İptal onayı", "kimde": "HEPSI"})
        assert c.post("/api/listeler", json={"tur": "IPTAL_ONAYI", "ifade": "iptal onayı"}).status_code == 201
        r = c.post("/api/calls", files={"dosya": ("t.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = {(f["tur"], f["metin"], f["konusmaci"]) for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert ("IPTAL_ONAYI", "iptal onayınızınızı", "TEMSILCI") in flagler


def test_toplu_ekleme(istemci):
    with istemci() as c:
        c.post("/api/flag-turleri", json={"ad": "Rakip"})
        c.post("/api/listeler", json={"tur": "RAKIP", "ifade": "x firması"})
        d = c.post("/api/listeler/toplu", json={"tur": "RAKIP", "metin": "X Firması\ny firması, z firması;y firması\n\na\n"}).json()
        assert d == {"eklenen": 2, "zaten_var": 2, "gecersiz": ["a"], "gecersiz_sayi": 1}
        assert sorted(x["ifade"] for x in c.get("/api/listeler", params={"tur": "RAKIP"}).json()) == ["x firması", "y firması", "z firması"]


def test_ara_kaynak_suzgeci(istemci):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])
    with istemci(stt=ListeStt()) as c:
        c.post("/api/listeler", json={"tur": "SIKAYET", "ifade": "daha ucuz"})
        r = c.post("/api/calls", files={"dosya": ("k.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        liste = c.get("/api/ara", params={"kaynak": "liste"}).json()
        assert liste["toplam"] == 1 and liste["cagri_sayisi"] == 1 and liste["sonuclar"][0]["metin"] == "daha ucuz"
        assert all(x["kaynak"] == "model" for x in c.get("/api/ara", params={"kaynak": "model"}).json()["sonuclar"])
        assert c.get("/api/ara", params={"kaynak": "yok"}).status_code == 422


def test_onizle_ve_ifade_sayilari(istemci):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])  # müşteri "x firması…", temsilci "kampanyamız…"
    with istemci(stt=ListeStt()) as c:
        r = c.post("/api/calls", files={"dosya": ("o.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        o = c.get("/api/listeler/onizle", params={"tur": "SIKAYET", "ifade": "X Firması"}).json()
        assert o["eslesme"] == 1 and o["cagri"] == 1 and o["taranan_cagri"] == 1
        assert o["ornekler"][0]["eslesen"] == "x firması" and o["ornekler"][0]["sonra"] == "daha ucuz veriyor"
        # temsilci sözü: Şikâyet temsilcide aranmaz, temsilcide aranan özel türde bulunur
        assert c.get("/api/listeler/onizle", params={"tur": "SIKAYET", "ifade": "kampanya"}).json()["eslesme"] == 0
        c.post("/api/flag-turleri", json={"ad": "Kampanya", "kimde": "HEPSI"})
        assert c.get("/api/listeler/onizle", params={"tur": "KAMPANYA", "ifade": "kampanya"}).json()["eslesme"] == 1
        c.post("/api/listeler/toplu", json={"tur": "KAMPANYA", "metin": "kampanya\nyok böyle bir şey"})
        say = c.get("/api/listeler/sayilar", params={"tur": "KAMPANYA"}).json()
        idler = {x["ifade"]: str(x["id"]) for x in c.get("/api/listeler").json()}
        assert say["ifadeler"][idler["kampanya"]] == {"eslesme": 1, "cagri": 1}
        assert say["ifadeler"][idler["yok böyle bir şey"]]["eslesme"] == 0


def test_ayarlari_disa_ice_aktar(istemci):
    with istemci() as c:
        c.post("/api/flag-turleri", json={"ad": "Rakip firma", "tanim": "başka firmaya geçme", "ipucu": "başka + geç",
                                          "anlam_esik": 0.85})
        c.post("/api/listeler", json={"tur": "RAKIP_FIRMA", "ifade": "başka operatöre geçeceğim"})
        c.post("/api/listeler", json={"tur": "SIKAYET", "ifade": "rezalet"})
        d = c.get("/api/ayarlar/disa-aktar")
        assert "attachment" in d.headers["content-disposition"]
        veri = d.json()
        assert veri["bicim"] == "ses-flag-ayarlar" and veri["turler"][0]["anlam_esik"] == 0.85
        assert veri["listeler"]["RAKIP_FIRMA"]["ara"] == ["başka operatöre geçeceğim"]
        assert veri["listeler"]["SIKAYET"]["ara"] == ["rezalet"]
        # birleştir: aynı dosya ikinci kez → yeni bir şey eklenmez
        y = c.post("/api/ayarlar/ice-aktar", json=veri).json()
        assert y["tur_eklenen"] == 0 and y["tur_guncellenen"] == 1 and y["ifade_eklenen"] == 0
        # değiştir: başka bir hâl kurulur, eskisi gider
        c.post("/api/listeler", json={"tur": "SIKAYET", "ifade": "berbat"})
        yeni = {**veri, "turler": [{**veri["turler"][0], "ad": "Rakip"}], "listeler": {"RAKIP_FIRMA": {"ara": ["rakibe geçiyorum"]}}}
        y = c.post("/api/ayarlar/ice-aktar", params={"mod": "degistir"}, json=yeni).json()
        # yerleşik küfür listesi (göç 0002) de dışa aktarılanlardadır; "değiştir" yeni dosyada olmadığı için onu da siler
        kufur = veri["listeler"]["KUFUR"]
        assert y["silinen_ifade"] == 3 + len(kufur["ara"]) + len(kufur.get("haric", [])) and y["ifade_eklenen"] == 1
        son = c.get("/api/ayarlar/disa-aktar").json()
        assert son["listeler"] == {"RAKIP_FIRMA": {"ara": ["rakibe geçiyorum"], "haric": []}}
        assert son["turler"][0]["ad"] == "Rakip"
        # hatalı dosya: hiçbir şey değişmez
        for kotu in ({"bicim": "baska"}, {**veri, "turler": [{"kod": "SIKAYET", "ad": "x"}]},
                     {**veri, "listeler": {"YOK": {"ara": ["x"]}}}):
            assert c.post("/api/ayarlar/ice-aktar", params={"mod": "degistir"}, json=kotu).status_code == 422
        assert c.get("/api/ayarlar/disa-aktar").json()["listeler"] == son["listeler"]


def test_ipucu_kapsam_ve_cumle_dene(istemci):
    """Canlı yardımcılar: ipucu listenin kaçına uyuyor; bir cümlede liste / hariç / ipucu / anlam ne yapar."""
    with istemci() as c:
        K = c.post("/api/flag-turleri", json={"ad": "Rakip firma"}).json()["kod"]
        for x in ("başka firmaya geçeceğim", "rakip şirkete gidiyorum", "numaramı taşıyacağım"):
            c.post("/api/listeler", json={"tur": K, "tip": "ara", "ifade": x})
        c.post("/api/listeler", json={"tur": K, "tip": "haric", "ifade": "geçmeyeceğim"})
        k = c.get("/api/listeler/ipucu-kapsam", params={"tur": K, "ipucu": "başka, rakip + geç"}).json()
        assert k["ifade_sayisi"] == 3 and k["kapsanan"] == 1 and set(k["kapsanmayan"]) == {
            "rakip şirkete gidiyorum", "numaramı taşıyacağım"}
        assert k["gruplar"] == [["baska", "rakip"], ["gec"]]

        d = c.get("/api/listeler/dene", params={"tur": K, "metin": "Ben BAŞKA FİRMAYA geçeceğim artık"}).json()
        assert d["liste"][0]["ifade"] == "başka firmaya geçeceğim" and (d["liste"][0]["bas"], d["liste"][0]["bit"]) == (1, 3)
        assert d["anlam_bakar"] is False  # tanım yok
        c.patch(f"/api/flag-turleri/{K}", json={"tanim": "Müşteri başka firmaya geçeceğini söylüyor",
                                                 "ipucu": "başka, rakip + geç, git"})
        d = c.get("/api/listeler/dene", params={"tur": K, "metin": "başka bir operatöre geçiyorum"}).json()
        assert not d["liste"] and d["ipucu"]["uyan"] == [0, 3] and d["anlam_bakar"] is True
        d = c.get("/api/listeler/dene", params={"tur": K, "metin": "başka bir şey soracağım"}).json()
        assert d["ipucu"]["eksik_gruplar"] == [1] and d["anlam_bakar"] is False
        d = c.get("/api/listeler/dene", params={"tur": K, "metin": "başka yere geçmeyeceğim"}).json()
        assert d["haric"] and d["anlam_bakar"] is False


def test_ipucu_yalniz_tanimdan():
    from flagapi.listeler import ipucu_oner

    assert ipucu_oner([], "müşteri faturasına itiraz ediyor") == "fatura, itiraz"
    o = ipucu_oner([], "müşteri başka bir firmaya geçeceğini söylüyor")
    assert o.startswith("başka, firma") and "söyl" not in o


def test_ipucu_oner_kaydedilmemis_tanim(istemci):
    """Liste boş, tanım henüz kaydedilmemiş: arayüzün gönderdiği tanımdan öneri gelir."""
    with istemci() as c:
        kod = c.post("/api/flag-turleri", json={"ad": "Fatura itirazı"}).json()["kod"]
        assert c.get(f"/api/flag-turleri/{kod}/ipucu-oner").json()["oneri"] is None
        r = c.get(f"/api/flag-turleri/{kod}/ipucu-oner", params={"tanim": "müşteri faturasına itiraz ediyor"})
        assert r.json()["oneri"] == "fatura, itiraz"


def test_tum_metinde_ara(istemci):
    """Flag'li olsun olmasın bütün metinde arar, hiçbir şeye flag koymaz; flag'siz süzgeci ve liste ile aynı eşleşme."""
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])
    with istemci(stt=ListeStt()) as c:
        r = c.post("/api/calls", files={"dosya": ("o.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        once = c.get("/api/ara").json()["toplam"]
        m = c.get("/api/metin-ara", params={"q": "Firma"}).json()  # 4+ harf: ekli hâli ("firması") de
        assert m["toplam"] == 1 and m["taranan_cagri"] == 1 and m["cagri_sayisi"] == 1 and m["flagsiz_sayi"] == 1
        s0 = m["sonuclar"][0]
        assert s0["konusmaci"] == "MUSTERI" and s0["kelimeler"][s0["eslesme"][0]] == "firması"
        assert s0["eslesen_flag"] == []
        assert c.get("/api/metin-ara", params={"q": "kampanya", "konusmaci": "MUSTERI"}).json()["toplam"] == 0
        assert c.get("/api/metin-ara", params={"q": "kampanya"}).json()["toplam"] == 1
        assert c.get("/api/ara").json()["toplam"] == once  # arama flag koymadı
        # kelime listesi "x firması"nı Şikâyet yapınca flag'siz süzgeci onu dışarıda bırakır
        c.post("/api/listeler", json={"tur": "SIKAYET", "ifade": "x firması"})
        assert c.post("/api/listeler/uygula").status_code == 202
        son = time.time() + 20
        while c.get("/api/listeler/uygula").json()["durum"] == "calisiyor" and time.time() < son:
            time.sleep(0.05)
        m = c.get("/api/metin-ara", params={"q": "firma"}).json()
        assert m["sonuclar"][0]["eslesen_flag"] == ["SIKAYET"] and m["flagsiz_sayi"] == 0
        assert c.get("/api/metin-ara", params={"q": "firma", "flagsiz": True}).json()["toplam"] == 0
        assert c.get("/api/metin-ara", params={"q": "ab"}).status_code == 200
        assert c.get("/api/metin-ara", params={"q": "a"}).status_code == 422
