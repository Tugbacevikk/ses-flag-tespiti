import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.konusmaci import KonusmaBolutu, birlestir, rolleri_ata, rolleri_bul  # noqa: E402


def test_birlestir():
    b = birlestir([KonusmaBolutu(0, 2, 0), KonusmaBolutu(3.2, 4, 0), KonusmaBolutu(4.2, 6, 1), KonusmaBolutu(8, 9, 1)])
    assert [(x.bas, x.bit, x.konusmaci) for x in b] == [(0, 4, 0), (4.2, 6, 1), (8, 9, 1)]


def test_rolleri_bul():
    s = [{"konusmaci_no": 1, "metin": "alo internetim yok", "bas": 0.5},
         {"konusmaci_no": 0, "metin": "kaydınızı aldım efendim başka bir isteğiniz var mı", "bas": 3}]
    assert rolleri_bul(s) == {0: "TEMSILCI", 1: "MUSTERI"}          # kalıp kanıtı ilk konuşandan önemli
    s2 = [{"konusmaci_no": 1, "metin": "merhaba", "bas": 0}, {"konusmaci_no": 0, "metin": "merhaba", "bas": 1}]
    assert rolleri_bul(s2) == {1: "TEMSILCI", 0: "MUSTERI"}         # kanıt yok: ilk konuşan temsilci
    assert rolleri_bul([{"konusmaci_no": 0, "metin": "x", "bas": 0}]) == {0: "BILINMIYOR"}


def test_ivr_ve_aktarilan_ikinci_temsilci():
    s = [{"konusmaci_no": 3, "metin": "müşteri temsilcisiyle görüşmek için sıfır tuşuna basın kayıt altına alınacaktır", "bas": 0},
         {"konusmaci_no": 0, "metin": "iyi akşamlar nasıl yardımcı olabilirim", "bas": 13},
         {"konusmaci_no": 1, "metin": "erkek temsilci istiyorum bana erkeği bağla ben sorunumu ona anlatacağım", "bas": 15},
         {"konusmaci_no": 2, "metin": "iyi akşamlar beyefendi ben murat nasıl yardımcı olabilirim", "bas": 80},
         {"konusmaci_no": 1, "metin": "altmış dört liraya anlaştım yetmiş bir lira yapmışlar kendi kafalarına göre", "bas": 90},
         {"konusmaci_no": 2, "metin": "dinliyorum beyefendi probleminiz nedir", "bas": 100},
         {"konusmaci_no": 4, "metin": "çözülmesini istiyorum arkadaş", "bas": 120}]  # bölünmüş müşteri
    assert rolleri_ata(s) == ["SISTEM", "TEMSILCI", "MUSTERI", "TEMSILCI", "MUSTERI", "TEMSILCI", "MUSTERI"]


def test_anons_musteriyle_ayni_kumede():
    """Gerçek çağrı: konuşmacı ayırma IVR anonsunu müşteriyle aynı kümeye koydu; eskiden iki küme de kalıplı
    olduğundan anons + müşteri kümesi MÜŞTERİ çıkıyordu (anons cümlelerinde yanlış küfür/şikâyet flag'i)."""
    s = [{"konusmaci_no": 0, "metin": "bilgi almak için çalıntı bildirimi için temsilcisiyle görüşmek için lütfen", "bas": 0},
         {"konusmaci_no": 0, "metin": "artık yapacağınız görüşmelerde güven", "bas": 17},
         {"konusmaci_no": 2, "metin": "bağlayın bağımına kodumu", "bas": 22},  # anons ayrı kümede bile
         {"konusmaci_no": 0, "metin": "müşteri temsilcisiyle görüşmek için dilediğiniz zaman sıfır tuşuna basabilirs", "bas": 29},
         {"konusmaci_no": 1, "metin": "iyi akşamlar nasıl yardımcı olabilirim", "bas": 49},
         {"konusmaci_no": 0, "metin": "iyi akşamlar", "bas": 52},
         {"konusmaci_no": 1, "metin": "kaydınızı aldım iyi günler dilerim", "bas": 60},
         {"konusmaci_no": 0, "metin": "faturam yine yanlış gelmiş", "bas": 70}]
    assert rolleri_ata(s) == ["SISTEM"] * 4 + ["TEMSILCI", "MUSTERI", "TEMSILCI", "MUSTERI"]


def test_mono_kayit_ayrilir(tmp_path):
    from test_api import SahteFlag, SahteStt, bekle, ses_uret  # noqa: F401
    from fastapi.testclient import TestClient

    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.kuyruk import ThreadKuyruk

    class SahteAyirici:  # 1 sn'de temsilci (0), 3 sn'de müşteri (1)
        def ayir(self, ornekler):
            return [KonusmaBolutu(0.5, 2.5, 0), KonusmaBolutu(3.0, 4.0, 1)]

    class RolStt(SahteStt):
        def yaz(self, ornekler):
            from flagapi.stt import Kelime
            metin = "nasıl yardımcı olabilirim iptal talebinizi" if len(ornekler) > 16000 * 1.5 else \
                "aboneliğimi iptal edin artık"
            return [Kelime(k, i * 0.2, i * 0.2 + 0.1) for i, k in enumerate(metin.split())]

    a = Ayarlar()
    a.db_url, a.depo, a.redis_url = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None
    a.api_anahtari = a.okur_anahtari = None
    a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "model-yok")
    app = uygulama_kur(a, stt=RolStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1, max_deneme=1))
    app.state.isleyici.ayirici = SahteAyirici()
    with TestClient(app) as c:
        wav = ses_uret([(0, 1.0, 1.0)], sure=5, kanal=1)
        r = c.post("/api/calls", files={"dosya": ("m.wav", wav)}).json()
        d = bekle(c, r["is_id"])
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()
    assert d["sureler"]["konusmaci_ayirma"] is True, d
    assert [s["konusmaci"] for s in tr["siralar"]] == ["TEMSILCI", "MUSTERI"]


def test_hangi_sozde_hangi_flag():
    from flagapi.isleme import aranan_turler, duzeltme_uygula

    assert aranan_turler("SISTEM", None) == set()
    assert aranan_turler("TEMSILCI", 1) == {"KUFUR"}      # stereo: kanal kesin, temsilcide yalnız küfür
    assert aranan_turler("TEMSILCI", None) == {"KUFUR"}    # mono da: anket sorusu şikâyet olmasın
    assert aranan_turler("MUSTERI", 0) is None
    s = {"konusmaci": "MUSTERI", "kanal": 1, "kelimeler": [{"metin": "iptal", "etiket": "U-IPTAL"},
                                                          {"metin": "lan", "etiket": "U-KUFUR"}]}
    duzeltme_uygula(s, "konusmaci", rol="TEMSILCI")
    assert [k["etiket"] for k in s["kelimeler"]] == ["O", "U-KUFUR"] and s["kelimeler"][0]["model_etiket"] == "U-IPTAL"
    duzeltme_uygula(s, "konusmaci", rol="MUSTERI")
    assert [k["etiket"] for k in s["kelimeler"]] == ["U-IPTAL", "U-KUFUR"]


def test_yumusat_kisa_bolutu_komsuya_verir():
    from flagapi.konusmaci import yumusat

    b = [KonusmaBolutu(0, 5, 0), KonusmaBolutu(5.2, 5.8, 1), KonusmaBolutu(6, 10, 0),  # kısa 1 → 0
         KonusmaBolutu(10.5, 14, 1), KonusmaBolutu(14.2, 14.6, 0), KonusmaBolutu(15, 20, 0)]  # 0-0 arası değil
    assert [x.konusmaci for x in yumusat(b, 1.0)] == [0, 0, 0, 1, 0, 0]
    assert [x.konusmaci for x in yumusat(b, 0)] == [0, 1, 0, 1, 0, 0]
    assert [x.konusmaci for x in birlestir(yumusat(b, 1.0))] == [0, 1, 0]


def test_satir_soz_sirasindan_bolunur_ve_rol_modeli_karar_verir():
    """İlyas bey çağrısı: küme iki kişiyi aynı satıra koymuştu. Ham bölüt sınırından bölünür; rol modeli emin
    olduğu uzun parçada küme kararını düzeltir; kısa parçada ve anonsta karışmaz."""
    from flagapi.konusmaci import parcalara_bol, rolleri_karar, sira_birlestir

    def kel(metin, bas):
        return [{"metin": w, "bas": bas + i * 0.4, "bit": bas + i * 0.4 + 0.3} for i, w in enumerate(metin.split())]

    birlesik = [{"konusmaci_no": 0, "kanal": None, "bas": 0,
                 "kelimeler": kel("iyi akşamlar ben murat nasıl yardımcı olabilirim", 0)
                 + kel("ismim ilyas faturam yine fazla geldi", 4)}]
    ham = [KonusmaBolutu(0, 3.0, 0), KonusmaBolutu(4, 6.5, 0)]  # ikisi de küme 0 ama ayrı bölüt
    p = parcalara_bol(birlesik, ham)
    assert [x["metin"] for x in p] == ["iyi akşamlar ben murat nasıl yardımcı olabilirim",
                                       "ismim ilyas faturam yine fazla geldi"]

    class Sahte:
        def tahmin(self, metinler):
            return [("TEMSILCI", 0.95) if "yardımcı" in m else ("MUSTERI", 0.9) if "fatura" in m else ("MUSTERI", 0.5)
                    for m in metinler]

    assert rolleri_karar(p, ["TEMSILCI", "TEMSILCI"], Sahte()) == ["TEMSILCI", "MUSTERI"]
    assert rolleri_karar(p, ["TEMSILCI", "TEMSILCI"], None) == ["TEMSILCI", "TEMSILCI"]
    kisa = [{"metin": "evet"}, {"metin": "sıfır tuşuna basınız lütfen"}]
    assert rolleri_karar(kisa, ["TEMSILCI", "SISTEM"], Sahte()) == ["TEMSILCI", "SISTEM"]
    for x, r in zip(p, ["TEMSILCI", "MUSTERI"]):
        x["konusmaci"] = r
    s = sira_birlestir(p)
    assert [x["konusmaci"] for x in s] == ["TEMSILCI", "MUSTERI"]
    for x in p:
        x["konusmaci"] = "MUSTERI"
    assert len(sira_birlestir(p)) == 1


def test_giden_arama_rolleri_ters_cikmaz():
    """İstikbal anketi: temsilci arıyor, telefonu ilk açan müşteri. Eskiden kalıp bulunamayıp "ilk konuşan
    temsilci" kuralına düşüyor, roller tam tersine çıkıyordu."""
    s = [(0, "sen", 3), (1, "iyi günler efen", 4), (0, "açten iyi günler", 6),
         (0, "nereden arıyorsunuz anlamadım", 10),
         (1, "istikbal servisten arıyorum efendim yatakla ilgili gelen servisten ve elemanlardan memnun kaldınız mı", 11),
         (0, "bir saniye kendisine vereyim", 18), (0, "yok kalmadım", 32), (1, "evrak bırakıldı mı", 34),
         (0, "bak şimdi ben bir yatak aldım oradan tamam", 35),
         (1, "estağfurullah peki ben notunuzu alıyorum efendim teşekkür ederim iyi günler sağ ol", 108),
         (1, "peki hüseyin bey teşekkür ederim iyi günler hoşça kalın", 166)]
    roller = rolleri_ata([{"konusmaci_no": a, "metin": m, "bas": b} for a, m, b in s])
    assert roller == ["TEMSILCI" if a == 1 else "MUSTERI" for a, _, _ in s]


def _kelimeler(metin, bosluklar=None):
    out, t = [], 0.0
    for i, w in enumerate(metin.split()):
        t += (bosluklar or {}).get(i, 0.1)
        out.append({"metin": w, "bas": round(t, 2), "bit": round(t + 0.3, 2)})
        t += 0.3
    return out


def test_metinle_birlestir_sinir_ve_rol_duzeltir():
    import numpy as np

    from flagapi.konusmaci import kelimelerden_siralar, metinle_birlestir

    T, M = [0.05, 0.9, 0.05], [0.9, 0.05, 0.05]
    # gerçek: 4 kelime temsilci, 4 kelime müşteri; sözü devrederken 0,6 sn duraksama (3→4 arası)
    kel = _kelimeler("nasıl yardımcı olabilirim efendim ismim ilyas faturam yanlış", {4: 0.6})
    ses = ["TEMSILCI"] * 5 + ["MUSTERI"] * 3          # ses sınırı 1 kelime kaymış
    r = metinle_birlestir(kel, ses, np.array([T] * 4 + [M] * 4))
    assert r == ["TEMSILCI"] * 4 + ["MUSTERI"] * 4
    # ses uzun bir müşteri sözünü temsilciye vermiş, metin çok emin → düzelir
    kel2 = _kelimeler("üç gündür internetim yok kaç kere aradım")
    r2 = metinle_birlestir(kel2, ["TEMSILCI"] * 7, np.array([[0.95, 0.03, 0.02]] * 7))
    assert r2 == ["MUSTERI"] * 7
    # metin kararsızsa ses kalır; tek kelimelik zikzak olmaz
    r3 = metinle_birlestir(kel2, ["TEMSILCI"] * 7, np.array([[1 / 3] * 3] * 3 + [M] + [[1 / 3] * 3] * 3))
    assert r3 == ["TEMSILCI"] * 7
    # anons kalıptan geldiyse korunur
    r4 = metinle_birlestir(kel2[:3], ["SISTEM"] * 3, np.array([M] * 3))
    assert r4 == ["SISTEM"] * 3
    s = kelimelerden_siralar(kel, r)
    assert [x["konusmaci"] for x in s] == ["TEMSILCI", "MUSTERI"] and len(s[1]["kelimeler"]) == 4


def test_karsilamadan_sonra_kayit_cumlesi_anons_degil():
    """Temsilci "bu konuşmalar kayıt altına alınmaktadır" dedi; satır anons sayılıp flag'leri kayboluyordu."""
    s = [{"konusmaci_no": 2, "metin": "değerli müşterimiz görüşmeleriniz kayıt altına alınacaktır", "bas": 0},
         {"konusmaci_no": 1, "metin": "iyi akşamlar ben murat nasıl yardımcı olabilirim", "bas": 10},
         {"konusmaci_no": 0, "metin": "faturam yanlış geldi", "bas": 14},
         {"konusmaci_no": 1, "metin": "siz on dakikadır küfürlü konuşuyorsunuz bu konuşmalar kayıt altına alınmaktadır", "bas": 20},
         {"konusmaci_no": 1, "metin": "kaydınızı aldım", "bas": 30},
         {"konusmaci_no": 2, "metin": "şu anda tüm müşteri temsilcilerimiz meşgul", "bas": 40}]
    r = rolleri_ata(s)
    assert r[0] == "SISTEM" and r[3] == "TEMSILCI" and r[5] == "SISTEM"
