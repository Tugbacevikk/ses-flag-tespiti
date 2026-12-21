"""API'nin uçtan uca testi: gerçek STT/flag modeli yerine sahteleri, gerçek kuyruk (thread) ve SQLite ile."""
from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.api import uygulama_kur  # noqa: E402
from flagapi.ayarlar import Ayarlar  # noqa: E402
from flagapi.kuyruk import ThreadKuyruk  # noqa: E402
from flagapi.ses import SR, bolutle, gercek_stereo_mu  # noqa: E402
from flagapi.stt import Kelime, parcalari_birlestir, tr_kucuk  # noqa: E402

# bölüt süresine göre "konuşma" (sahte STT bunu döndürür)
CUMLELER = {
    1: "aboneliğimi iptal edin artık",          # müşteri
    2: "iptal talebinizi anlıyorum efendim",    # temsilci: 'iptal' geçiyor ama flag OLMAMALI
    3: "üç gündür internetim çekmiyor",          # müşteri
}


class SahteStt:
    ad = "sahte"

    def __init__(self, hata: bool = False):
        self.hata = hata

    def yaz(self, ornekler):
        if self.hata:
            raise RuntimeError("model çöktü")
        sn = round(len(ornekler) / SR)
        kel = CUMLELER.get(sn, "").split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


class SahteFlag:
    surum = "sahte:1"
    KALIP = {("aboneliğimi", "iptal", "edin"): "IPTAL", ("iptal", "talebinizi"): "IPTAL",
             ("üç", "gündür", "internetim", "çekmiyor"): "SIKAYET"}

    def etiketle(self, cumleler, baglamlar=None):
        sonuc = []
        for c in cumleler:
            et = ["O"] * len(c)
            for kalip, tur in self.KALIP.items():
                n = len(kalip)
                for i in range(len(c) - n + 1):
                    if tuple(c[i:i + n]) == kalip:
                        et[i:i + n] = [f"B-{tur}"] + [f"I-{tur}"] * (n - 2) + [f"L-{tur}"]
            sonuc.append(et)
        return sonuc


def ses_uret(bolumler: list[tuple[int, float, float]], sure: float = 12.0, kanal: int = 2) -> bytes:
    """bolumler: (kanal, başlangıç sn, süre sn) — o aralıkta 'konuşma' (gürültülü sinüs)."""
    rng = np.random.default_rng(0)
    ses = rng.normal(0, 0.001, (int(sure * SR), kanal)).astype(np.float32)
    for k, bas, s in bolumler:
        t = np.arange(int(s * SR)) / SR
        ses[int(bas * SR): int((bas + s) * SR), k] += 0.3 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
    tampon = io.BytesIO()
    sf.write(tampon, ses, SR, format="WAV")
    return tampon.getvalue()


def _pg_sifirla(url: str) -> None:
    """TEST_DB_URL (PostgreSQL) verilmişse her testten önce şema boşaltılır: testler gerçek PostgreSQL'de de koşar
    (SQLite sütun uzunluğu gibi kısıtları uygulamaz; K-047)."""
    from sqlalchemy import create_engine, text
    m = create_engine(url)
    with m.begin() as b:  # önceki testlerin açık bıraktığı bağlantılar kapanır (bağlantı sınırı dolmasın)
        b.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                       "WHERE datname = current_database() AND pid <> pg_backend_pid()"))
        b.execute(text("DROP SCHEMA public CASCADE"))
        b.execute(text("CREATE SCHEMA public"))
    m.dispose()


@pytest.fixture
def istemci(tmp_path):
    pg = os.getenv("TEST_DB_URL")
    if pg:
        _pg_sifirla(pg)

    def kur(stt=None, flag=None, anahtar=None, okur=None, ses_sakla=True, kufur_listesi=None, anlam=None):
        a = Ayarlar()
        a.anlam_modeli = anlam  # anlamdan bul: varsayılan kapalı (ortamdaki ANLAM_MODELI testi etkilemesin)
        a.db_url, a.depo, a.redis_url = pg or f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "sesler", None
        a.api_anahtari, a.okur_anahtari = anahtar, okur
        a.ses_sakla = ses_sakla  # testlerin çoğu sesi dinliyor; varsayılan (hayir) ayrı testte
        a.kufur_listesi = kufur_listesi
        # yerel modeller testi etkilemesin (geliştiricinin modeller/ klasöründe rol / konuşmacı modeli olabilir)
        a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "model-yok")
        app = uygulama_kur(a, stt=stt or SahteStt(), flag=flag or SahteFlag(), kuyruk=ThreadKuyruk(1, max_deneme=2))
        return TestClient(app)
    return kur


def bekle(c: TestClient, is_id: str, sn: float = 20) -> dict:
    son = time.time() + sn
    while time.time() < son:
        d = c.get(f"/api/jobs/{is_id}").json()
        if d["durum"] in ("bitti", "hata"):
            return d
        time.sleep(0.05)
    raise TimeoutError(d)


def test_stereo_kanal_ayrimi_ve_flagler(istemci):
    # kanal 0 = müşteri, kanal 1 = temsilci
    wav = ses_uret([(1, 0.5, 2.0), (0, 3.5, 1.0), (1, 5.5, 2.0), (0, 8.5, 3.0)])
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("cagri.wav", wav, "audio/wav")},
                   data={"ek_bilgi": '{"santral_id": "A1"}'})
        assert r.status_code == 202, r.text
        d = bekle(c, r.json()["is_id"])
        assert d["durum"] == "bitti", d
        assert d["sureler"]["stereo"] is True

        tr = c.get(f"/api/calls/{r.json()['cagri_id']}/transcript").json()
        assert [s["konusmaci"] for s in tr["siralar"]] == ["TEMSILCI", "MUSTERI", "TEMSILCI", "MUSTERI"]
        assert tr["model_surumu"] == "sahte:1" and tr["stt_motoru"] == "sahte"
        assert tr["siralar"][1]["kelimeler"][1] == {"metin": "iptal", "bas": pytest.approx(tr["siralar"][1]["kelimeler"][1]["bas"]),
                                                   "bit": pytest.approx(tr["siralar"][1]["kelimeler"][1]["bit"]),
                                                   "etiket": "I-IPTAL"}

        # temsilci sırasında görünen etiket O; modelin ham çıktısı ayrı alanda
        temsilci = tr["siralar"][0]["kelimeler"]
        assert [k["etiket"] for k in temsilci] == ["O"] * len(temsilci)
        assert temsilci[0]["model_etiket"] == "B-IPTAL"

        flagler = c.get(f"/api/calls/{r.json()['cagri_id']}/flags").json()
        # temsilcinin "iptal talebinizi" sözü model tarafından etiketlense de flag sayılmaz
        assert [(f["tur"], f["metin"], f["konusmaci"]) for f in flagler] == [
            ("IPTAL", "aboneliğimi iptal edin", "MUSTERI"), ("SIKAYET", "üç gündür internetim çekmiyor", "MUSTERI")]
        assert 3.0 < flagler[0]["bas"] < 4.5

        detay = c.get(f"/api/calls/{r.json()['cagri_id']}").json()
        assert detay["flag_sayilari"] == {"IPTAL": 1, "SIKAYET": 1} and detay["ek_bilgi"] == {"santral_id": "A1"}
        assert c.get("/api/calls", params={"flag": "IPTAL"}).json()["toplam"] == 1
        assert c.get("/api/calls", params={"flag": "KUFUR"}).json()["toplam"] == 0
        assert c.get(f"/api/calls/{r.json()['cagri_id']}/audio").content == wav

        # flag arama: tür, metin, dosya, tarih süzgeçleri
        a = c.get("/api/ara", params={"tur": ["IPTAL", "KUFUR"]}).json()
        assert a["toplam"] == 1 and a["ozet"] == {"IPTAL": 1} and a["cagri_sayisi"] == 1
        assert a["sonuclar"][0]["metin"] == "aboneliğimi iptal edin" and a["sonuclar"][0]["dosya"] == "cagri.wav"
        assert c.get("/api/ara", params={"q": "İNTERNETİM"}).json()["toplam"] == 1  # Türkçe küçültme
        assert c.get("/api/ara", params={"q": "internetim"}).json()["toplam"] == 1
        assert c.get("/api/ara", params={"dosya": "yok"}).json()["toplam"] == 0
        assert c.get("/api/ara", params={"bas_tarih": "2999-01-01"}).json()["toplam"] == 0
        assert c.get("/api/ara").json()["ozet"] == {"IPTAL": 1, "SIKAYET": 1}
        assert c.get("/api/ara", params={"tur": "XYZ"}).status_code == 422
        assert c.get("/api/ara", params={"bas_tarih": "dün"}).status_code == 422


def test_stt_motoru_degisince_yeni_analiz_eskisi_kalir(istemci):
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)

    class BaskaStt(SahteStt):
        ad = "whisper:large-v3-turbo"

    with istemci() as c:
        r1 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        bekle(c, r1["is_id"])
    with istemci(stt=BaskaStt()) as c:
        r2 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert r2["tekrar"] is False and r2["cagri_id"] != r1["cagri_id"]
        bekle(c, r2["is_id"])
        assert c.get(f"/api/calls/{r2['cagri_id']}").json()["stt_motoru"] == "whisper:large-v3-turbo"
        assert c.get(f"/api/calls/{r1['cagri_id']}").json()["stt_motoru"] == "sahte"
        r3 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert r3["tekrar"] is True and r3["cagri_id"] == r2["cagri_id"]

    class InceAyarli(SahteStt):
        ad = "whisper:whisper-tel-ct2"

    with istemci(stt=InceAyarli()) as c:  # aynı motor türü, başka model → yine yeni analiz
        r4 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert r4["tekrar"] is False and r4["cagri_id"] not in (r1["cagri_id"], r2["cagri_id"])
        bekle(c, r4["is_id"])


def test_ayni_dosya_tekrar_islenmez(istemci):
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci() as c:
        r1 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        bekle(c, r1["is_id"])
        r2 = c.post("/api/calls", files={"dosya": ("kopya.wav", wav)}).json()
        assert r2["tekrar"] is True and r2["cagri_id"] == r1["cagri_id"]


def test_mono_kayitta_rol_bilinmiyor(istemci):
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("m.wav", wav)}).json()
        assert bekle(c, r["is_id"])["sureler"]["stereo"] is False
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()
        assert [s["konusmaci"] for s in tr["siralar"]] == ["BILINMIYOR"]


def test_hata_yeniden_denenir_sonra_birakilir(istemci):
    with istemci(stt=SahteStt(hata=True)) as c:
        r = c.post("/api/calls", files={"dosya": ("h.wav", ses_uret([(0, 1, 1)], 3, 1))}).json()
        d = bekle(c, r["is_id"])
        assert d["durum"] == "hata" and d["deneme"] == 2 and "model çöktü" in d["hata"]
        assert c.get(f"/api/calls/{r['cagri_id']}").json()["durum"] == "hata"
        assert c.get(f"/api/calls/{r['cagri_id']}/transcript").status_code == 409


def test_gecersiz_yuklemeler(istemci):
    with istemci() as c:
        assert c.post("/api/calls", files={"dosya": ("x.exe", b"MZ")}).status_code == 415
        assert c.post("/api/calls", files={"dosya": ("bos.wav", b"")}).status_code == 422
        assert c.post("/api/calls", files={"dosya": ("a.wav", b"x")}, data={"ek_bilgi": "[1]"}).status_code == 422
        assert c.get("/api/calls/yok").status_code == 404


def test_inceleme_ve_ozet(istemci):
    wav = ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("i.wav", wav)}).json()
        bekle(c, r["is_id"])
        flagler = c.get(f"/api/calls/{r['cagri_id']}/flags").json()
        ipt = next(f for f in flagler if f["tur"] == "IPTAL")
        sik = next(f for f in flagler if f["tur"] == "SIKAYET")
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "flag_id": ipt["id"], "karar": "dogru"}).status_code == 201
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "flag_id": sik["id"], "karar": "yanlis",
                                            "not": "bilgi sorusu"}).status_code == 201
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "karar": "eksik", "dogru_tur": "KUFUR",
                                            "sira_no": 0, "kelime_bas": 3, "kelime_bit": 3}).status_code == 201
        # eksik bilgi → 422
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "karar": "eksik"}).status_code == 422
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "karar": "dogru"}).status_code == 422
        o = c.get("/api/reports/summary").json()
        assert o["turler"]["IPTAL"]["kesinlik"] == 1.0 and o["turler"]["SIKAYET"]["kesinlik"] == 0.0
        assert o["turler"]["KUFUR"]["model_kacirdi"] == 1
        s = c.get("/api/saglik").json()
        assert s["durum"] == "ok" and s["model_surumu"] == "sahte:1"


def test_bolutleme_ve_stereo_algilama():
    rng = np.random.default_rng(1)
    k = rng.normal(0, 0.001, SR * 10).astype(np.float32)
    k[SR * 2: SR * 3] += 0.3
    k[int(SR * 3.3): SR * 4] += 0.3   # 0.3 sn boşluk → aynı bölüt
    k[SR * 7: SR * 8] += 0.3
    b = bolutle(k)
    assert len(b) == 2 and 1.7 < b[0].bas < 2.0 and 3.9 < b[0].bit < 4.3
    tek = np.stack([k, k])
    assert gercek_stereo_mu(tek) is False
    assert gercek_stereo_mu(np.stack([k, rng.normal(0, 0.1, k.size).astype(np.float32)])) is True


def test_mihu_parcalari_kelimeye():
    kel = parcalari_birlestir(["▁ABONE", "LİĞİMİ", "▁İPTAL", "▁ET", "MEK"], [0.0, 0.2, 0.6, 1.0, 1.1], 1.5)
    assert [k.metin for k in kel] == ["aboneliğimi", "iptal", "etmek"]
    assert kel[0].bas == 0.0 and kel[0].bit == 0.6 and kel[-1].bit == 1.5
    assert tr_kucuk("IŞIK İPTAL") == "ışık iptal"


def test_env_dosyasi(tmp_path, monkeypatch):
    from flagapi.ayarlar import _env_dosyasi_oku
    (tmp_path / ".env").write_text('# yorum\nMIHU_DIR="D:\\\\a b\\\\mihu"\nSTT_MOTORU=yok\n', encoding="utf-8")
    monkeypatch.delenv("MIHU_DIR", raising=False)
    monkeypatch.setenv("STT_MOTORU", "mihu")  # zaten tanımlı olan ezilmez
    _env_dosyasi_oku(tmp_path / ".env")
    import os
    assert os.environ["MIHU_DIR"] == "D:\\\\a b\\\\mihu".replace("\\\\\\\\", "\\\\") or os.environ["MIHU_DIR"].endswith("mihu")
    assert os.environ["STT_MOTORU"] == "mihu"


class SayanStt(SahteStt):
    def __init__(self):
        super().__init__()
        self.cagri = 0

    def yaz(self, ornekler):
        self.cagri += 1
        return super().yaz(ornekler)


class YeniFlag(SahteFlag):
    """'Yeni eğitilmiş model': iptal'i bulmaz, internet şikâyetini bulur, ayrıca 'artık' kelimesini SIKAYET sayar."""
    surum = "sahte:2"
    KALIP = {("üç", "gündür", "internetim", "çekmiyor"): "SIKAYET", ("edin", "artık"): "SIKAYET"}


def test_yeniden_flagleme_stt_calistirmaz(tmp_path):
    a = Ayarlar()
    a.db_url, a.depo, a.redis_url = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "sesler", None
    stt = SayanStt()
    app = uygulama_kur(a, stt=stt, flag=SahteFlag(), kuyruk=ThreadKuyruk(1))
    with TestClient(app) as c:
        r = c.post("/api/calls", files={"dosya": ("y.wav", ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], 8, 1))}).json()
        bekle(c, r["is_id"])
        stt_sayisi = stt.cagri
        assert {f["tur"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()} == {"IPTAL", "SIKAYET"}

        # model değişti: aynı uygulamanın işleyicisine yeni flag modeli tak
        app.state.isleyici.flag = YeniFlag()
        y = c.post(f"/api/calls/{r['cagri_id']}/flagle").json()
        assert y["eski_model"] == "sahte:1" and y["yeni_model"] == "sahte:2"
        assert y["kalkan"] == 1 and y["eklenen"] == 1  # IPTAL gitti, "edin artık" geldi
        assert stt.cagri == stt_sayisi                  # ses yeniden çevrilmedi
        f = c.get(f"/api/calls/{r['cagri_id']}/flags").json()
        assert sorted((x["tur"], x["metin"]) for x in f) == [("SIKAYET", "edin artık"), ("SIKAYET", "üç gündür internetim çekmiyor")]
        assert all(x["model_surumu"] == "sahte:2" for x in f)
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()
        assert tr["model_surumu"] == "sahte:2" and "B-IPTAL" not in str(tr)

        # toplu: sürümü güncel olan atlanır
        assert c.post("/api/flagle").json()["cagri"] == 0
        assert c.post("/api/flagle", params={"hepsi": True}).json()["cagri"] == 1


def test_kimlik(istemci):
    c = istemci(anahtar="gizli-yonetici", okur="gizli-okur")
    assert c.get("/api/saglik").json()["kimlik"] == "anahtar"          # sağlık açık
    assert c.get("/api/calls").status_code == 401
    assert c.get("/api/calls", headers={"Authorization": "Bearer yanlis"}).status_code == 401
    assert c.get("/api/calls", headers={"Authorization": "Bearer gizli-okur"}).status_code == 200
    assert c.post("/api/flagle", headers={"X-API-Key": "gizli-okur"}).status_code == 403
    assert c.post("/api/flagle", headers={"X-API-Key": "gizli-yonetici"}).status_code == 200


def test_kimliksiz_gelistirme(istemci):
    c = istemci()
    assert c.get("/api/saglik").json()["kimlik"] == "kapali"
    assert c.get("/api/calls").status_code == 200


def test_kvkk_silme_ve_saklama(istemci):
    from datetime import datetime, timedelta

    from flagapi.saklama import temizle

    wav1 = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    wav2 = ses_uret([(0, 1.0, 3.0)], sure=5, kanal=1)
    with istemci() as c:
        r1 = c.post("/api/calls", files={"dosya": ("a.wav", wav1)}).json()
        r2 = c.post("/api/calls", files={"dosya": ("b.wav", wav2)}).json()
        bekle(c, r1["is_id"]), bekle(c, r2["is_id"])
        # silme talebi
        assert c.delete(f"/api/calls/{r1['cagri_id']}").status_code == 200
        assert c.get(f"/api/calls/{r1['cagri_id']}").status_code == 404
        # saklama: 40 gün sonra ses silinir (30 gün), metin kalır (365 gün)
        a, Oturum = c.app.state.ayarlar, c.app.state.oturum
        a.ses_saklama_gun, a.metin_saklama_gun = 30, 365
        assert temizle(a, Oturum, datetime.now() + timedelta(days=40)) == {"ses_silinen": 1, "cagri_silinen": 0}
        assert c.get(f"/api/calls/{r2['cagri_id']}/audio").status_code == 410
        assert c.get(f"/api/calls/{r2['cagri_id']}/transcript").status_code == 200
        # 400 gün sonra çağrı tümüyle silinir
        assert temizle(a, Oturum, datetime.now() + timedelta(days=400))["cagri_silinen"] == 1
        assert c.get("/api/calls").json()["toplam"] == 0


def test_maskeleme_analizde(istemci):
    class NumaraStt(SahteStt):
        def yaz(self, ornekler):
            kel = "kart numaram beş dört üç iki bir altı yedi sekiz".split()
            return [Kelime(k, i * 0.3, i * 0.3 + 0.2) for i, k in enumerate(kel)]

    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci(stt=NumaraStt()) as c:
        r = c.post("/api/calls", files={"dosya": ("n.wav", wav)}).json()
        d = bekle(c, r["is_id"])
        assert d["sureler"]["maskelenen_kelime"] == 8
        kel = [k["metin"] for k in c.get(f"/api/calls/{r['cagri_id']}/transcript").json()["siralar"][0]["kelimeler"]]
        assert kel == ["kart", "numaram"] + ["[NUMARA]"] * 8


def test_arayuz_duzeltmeleri(istemci):
    """Arayüzden düzeltme: flag sil / tür değiştir / ekle / onayla / konuşmacı değiştir; yeniden flag'lemede korunur."""
    wav = ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("d.wav", wav)}).json()
        bekle(c, r["is_id"])
        cid = r["cagri_id"]
        tr = c.get(f"/api/calls/{cid}/transcript").json()
        flagler = c.get(f"/api/calls/{cid}/flags").json()
        ilk = flagler[0]
        no, bas, bit = ilk["sira_no"], ilk["kelime_bas"], ilk["kelime_bit"]
        sayi = len(flagler)

        def duzelt(**k):
            return c.post(f"/api/calls/{cid}/duzelt", json={"sira_no": no, **k})

        # onay: değişiklik yok, rapora "doğru" olarak girer
        assert duzelt(islem="flag_dogru", kelime_bas=bas, kelime_bit=bit).status_code == 200
        # tür değiştir
        yeni = duzelt(islem="flag_tur", kelime_bas=bas, kelime_bit=bit, tur="KUFUR").json()
        assert yeni["siralar"][no]["kelimeler"][bas]["etiket"].endswith("-KUFUR")
        assert any(f["tur"] == "KUFUR" and f["kelime_bas"] == bas for f in c.get(f"/api/calls/{cid}/flags").json())
        # sil
        duzelt(islem="flag_sil", kelime_bas=bas, kelime_bit=bit)
        assert len(c.get(f"/api/calls/{cid}/flags").json()) == sayi - 1
        # eksik flag ekle (sıranın son kelimesi)
        son = len(tr["siralar"][no]["kelimeler"]) - 1
        assert duzelt(islem="flag_ekle", kelime_bas=son, kelime_bit=son, tur="IADE").status_code == 200
        assert any(f["tur"] == "IADE" for f in c.get(f"/api/calls/{cid}/flags").json())
        # geçersiz aralık / tür eksik
        assert duzelt(islem="flag_ekle", kelime_bas=0, kelime_bit=999, tur="IADE").status_code == 422
        assert duzelt(islem="flag_tur", kelime_bas=0, kelime_bit=0).status_code == 422
        # yeniden flag'leme düzeltmeleri geri almaz
        c.post(f"/api/calls/{cid}/flagle")
        f2 = c.get(f"/api/calls/{cid}/flags").json()
        assert any(f["tur"] == "IADE" for f in f2) and not any(f["kelime_bas"] == bas and f["sira_no"] == no
                                                               and f["tur"] != "IADE" for f in f2)
        # temsilci sözünde yalnız küfür aranır: İADE gizlenir (model_etiket'te saklı), müşteri yapılınca geri gelir
        duzelt(islem="konusmaci", konusmaci="TEMSILCI")
        assert not [f for f in c.get(f"/api/calls/{cid}/flags").json() if f["sira_no"] == no and f["tur"] != "KUFUR"]
        # anons yap → flag'ler gizlenir, anonsa flag eklenmez; müşteri yap → modelin flag'leri geri gelir
        duzelt(islem="konusmaci", konusmaci="SISTEM")
        assert not [f for f in c.get(f"/api/calls/{cid}/flags").json() if f["sira_no"] == no]
        assert duzelt(islem="flag_ekle", kelime_bas=0, kelime_bit=0, tur="IADE").status_code == 422
        t3 = duzelt(islem="konusmaci", konusmaci="MUSTERI").json()
        assert t3["siralar"][no]["konusmaci"] == "MUSTERI"
        assert [f for f in c.get(f"/api/calls/{cid}/flags").json() if f["sira_no"] == no]
        assert {d["karar"] for d in t3["duzeltmeler"]} == {"dogru", "tur_degisti", "yanlis", "eksik", "konusmaci"}
        o = c.get("/api/reports/summary").json()
        assert o["turler"][ilk["tur"]]["incelenen"] >= 2



def test_rolleri_ters_cevir(istemci):
    wav = ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("r.wav", wav)}).json()
        bekle(c, r["is_id"])
        cid = r["cagri_id"]
        once = [s["konusmaci"] for s in c.get(f"/api/calls/{cid}/transcript").json()["siralar"]]
        karsi = {"MUSTERI": "TEMSILCI", "TEMSILCI": "MUSTERI"}
        t = c.post(f"/api/calls/{cid}/rolleri-degistir").json()
        assert [s["konusmaci"] for s in t["siralar"]] == [karsi.get(k, k) for k in once]
        t2 = c.post(f"/api/calls/{cid}/rolleri-degistir").json()
        assert [s["konusmaci"] for s in t2["siralar"]] == once


def test_satir_bol_ve_birlestir(istemci):
    from flagapi.isleme import bilou_onar

    assert bilou_onar(["B-SIKAYET", "I-SIKAYET"]) == ["B-SIKAYET", "L-SIKAYET"]  # bölünmüş öbek onarılır
    assert bilou_onar(["I-KUFUR", "O", "L-IPTAL"]) == ["U-KUFUR", "O", "U-IPTAL"]
    wav = ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("b.wav", wav)}).json()
        bekle(c, r["is_id"])
        cid = r["cagri_id"]
        once = c.get(f"/api/calls/{cid}/transcript").json()["siralar"]
        n = len(once)
        k = max(range(n), key=lambda i: len(once[i]["kelimeler"]))
        kel = once[k]["kelimeler"]
        assert len(kel) >= 2
        # sonraki satırda bir onay olsun: numarası kaymalı
        if k + 1 < n:
            c.post(f"/api/calls/{cid}/duzelt", json={"islem": "flag_dogru", "sira_no": k + 1, "kelime_bas": 0,
                                                     "kelime_bit": 0})
        t = c.post(f"/api/calls/{cid}/satir", json={"islem": "bol", "sira_no": k, "kelime_bas": 1}).json()
        assert len(t["siralar"]) == n + 1
        assert [s["no"] for s in t["siralar"]] == list(range(n + 1))
        assert len(t["siralar"][k]["kelimeler"]) == 1 and len(t["siralar"][k + 1]["kelimeler"]) == len(kel) - 1
        if k + 1 < n:
            assert any(d["karar"] == "dogru" and d["sira_no"] == k + 2 for d in t["duzeltmeler"])
        for f in c.get(f"/api/calls/{cid}/flags").json():  # flag'ler yeni numaralarla
            assert t["siralar"][f["sira_no"]]["kelimeler"][f["kelime_bas"]]["metin"]
        assert c.post(f"/api/calls/{cid}/satir", json={"islem": "bol", "sira_no": k, "kelime_bas": 5}).status_code == 422
        t2 = c.post(f"/api/calls/{cid}/satir", json={"islem": "birlestir", "sira_no": k + 1}).json()
        assert len(t2["siralar"]) == n and [w["metin"] for w in t2["siralar"][k]["kelimeler"]] == [w["metin"] for w in kel]
        assert c.post(f"/api/calls/{cid}/satir", json={"islem": "birlestir", "sira_no": 0}).status_code == 422


def test_emin_degilim(istemci):
    """'Emin değilim' (BILINMIYOR): flag'ler kalır, ölçümde sayılmaz."""
    wav = ses_uret([(0, 1.0, 1.0), (0, 4.0, 3.0)], sure=8, kanal=1)
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("e.wav", wav)}).json()
        bekle(c, r["is_id"])
        cid = r["cagri_id"]
        once = len([f for f in c.get(f"/api/calls/{cid}/flags").json() if f["sira_no"] == 0])
        t = c.post(f"/api/calls/{cid}/duzelt", json={"islem": "konusmaci", "sira_no": 0, "konusmaci": "BILINMIYOR"}).json()
        assert t["siralar"][0]["konusmaci"] == "BILINMIYOR"
        assert len([f for f in c.get(f"/api/calls/{cid}/flags").json() if f["sira_no"] == 0]) == once


def test_ses_saklanmaz_sonuc_kalir(istemci, tmp_path):
    """SES_SAKLA=hayir (varsayılan): analiz bitince ses silinir; metin, flag ve arama kalır."""
    assert Ayarlar().ses_sakla is False
    with istemci(ses_sakla=False) as c:
        r = c.post("/api/calls", files={"dosya": ("s.wav", ses_uret([(0, 1.0, 1.0)], 3, 1))}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        assert list((tmp_path / "sesler").glob("*")) == []
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript")
        assert tr.status_code == 200 and tr.json()["ses_var"] is False and tr.json()["siralar"]
        assert c.get(f"/api/calls/{r['cagri_id']}/audio").status_code == 410
    with istemci(stt=SahteStt(hata=True), ses_sakla=False) as c:  # son deneme hatalı: ses yine kalmaz
        r = c.post("/api/calls", files={"dosya": ("h.wav", ses_uret([(0, 1, 1)], 4, 1))}).json()
        assert bekle(c, r["is_id"])["durum"] == "hata"
        assert list((tmp_path / "sesler").glob("*")) == []


def test_eski_sesler_de_temizlenir(istemci):
    from flagapi.saklama import temizle

    with istemci(ses_sakla=True) as c:  # önce saklanan bir ses
        r = c.post("/api/calls", files={"dosya": ("e.wav", ses_uret([(0, 1.0, 1.0)], 3, 1))}).json()
        bekle(c, r["is_id"])
        a, Oturum = c.app.state.ayarlar, c.app.state.oturum
        a.ses_sakla = False  # ayar sonradan kapatıldı
        assert temizle(a, Oturum)["ses_silinen"] == 1
        assert c.get(f"/api/calls/{r['cagri_id']}/transcript").json()["ses_var"] is False


def test_kufur_listesi_modelin_kacirdigini_ekler(istemci, tmp_path):
    """Model KÜFÜR demese de yerleşik küfür listesi (göç 0002) eklenir: müşteride ve TEMSİLCİDE; eski ek dosya
    listeye aktarılır; firma arayüzden silebilir."""
    class KufurStt(SahteStt):
        def yaz(self, ornekler):
            sn = round(len(ornekler) / SR)
            metin = {1: "salak mısınız siz", 2: "sana ne be zibidi", 3: "sistem çok yavaş"}.get(sn, "")
            kel = metin.split()
            adim = len(ornekler) / SR / max(1, len(kel))
            return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]

    ek = tmp_path / "liste.txt"
    ek.write_text("# ek küfürler\nzibidi\n", encoding="utf-8")
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])  # müşteri, temsilci, müşteri
    with istemci(stt=KufurStt(), kufur_listesi=str(ek)) as c:
        r = c.post("/api/calls", files={"dosya": ("k.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = c.get(f"/api/calls/{r['cagri_id']}/flags").json()
        kufur = {(f["metin"], f["konusmaci"], f["model_surumu"]) for f in flagler if f["tur"] == "KUFUR"}
        # K-035: sözlük KÜFÜR kelime listesinde (göç 0002 + eski dosya aktarımı) → kaynak "liste"
        assert kufur == {("salak", "MUSTERI", "liste"), ("zibidi", "TEMSILCI", "liste")}
        liste = {x["ifade"]: x["ekleyen"] for x in c.get("/api/listeler", params={"tur": "KUFUR"}).json()}
        assert liste["salak"] == "sistem" and liste["zibidi"] == "sistem (kufur_listesi)" and len(liste) >= 50
        # firma silerse o kelime artık aranmaz (sözlük ayrı katmanken silinemiyordu)
        sil = next(x["id"] for x in c.get("/api/listeler", params={"tur": "KUFUR"}).json() if x["ifade"] == "salak")
        assert c.delete(f"/api/listeler/{sil}").status_code in (200, 204)
        c.post(f"/api/calls/{r['cagri_id']}/flagle")
        assert not [f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json() if f["metin"] == "salak"]
        ara = c.get("/api/ara", params={"tur": "KUFUR", "konusmaci": "TEMSILCI"}).json()
        assert ara["toplam"] == 1 and ara["sonuclar"][0]["metin"] == "zibidi"


def test_kufur_listesi_modelin_etiketini_degistirmez():
    """Göç 0002'nin eklediği yerleşik küfürler kelime listesi kuralıyla eşleşir; modelin etiketi değişmez."""
    from flagapi.listeler import Katman, ifade_normal

    k = Katman(ara={"KUFUR": [tuple(ifade_normal(x).split()) for x in ("salak", "belanı versin", "orospu çocu")]})
    assert k.uygula(["siz", "salaksınız"], ["O", "O"])[0] == ["O", "U-KUFUR"]
    assert k.uygula(["bu", "salak", "sistem"], ["B-SIKAYET", "I-SIKAYET", "L-SIKAYET"])[0] == [
        "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]
    assert k.uygula(["allah", "belanı", "versin"], ["O", "O", "O"])[0] == ["O", "B-KUFUR", "L-KUFUR"]
    assert k.uygula(["orospu", "çocuğu"], ["O", "O"])[0] == ["B-KUFUR", "L-KUFUR"]


def test_metrikler(istemci):
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("m.wav", ses_uret([(0, 1.0, 1.0)], 3, 1))}).json()
        bekle(c, r["is_id"])
        m = c.get("/api/metrics")
        assert m.status_code == 200 and m.headers["content-type"].startswith("text/plain")
        t = m.text
        assert 'flag_cagri{durum="bitti"} 1' in t and "flag_kuyruk_bekleyen 0" in t and "flag_isci_canli 1" in t
        assert 'flag_http_istek_toplam{yontem="POST",yol="/api/calls",kod="202"} 1' in t
        assert 'yol="/api/jobs/{id}"' in t and "flag_analiz_son100_rtf_ort" in t


def test_kufur_haric_can_sikintisi(istemci):
    """Göç 0004: "canımı sıktı" KÜFÜR değil; hariç listesi model flag'ini kaldırır, gerçek küfür kalır."""
    from flagapi.listeler import Katman, ifade_normal

    with istemci() as c:
        haric = [x["ifade"] for x in c.get("/api/listeler", params={"tur": "KUFUR"}).json() if x["tip"] == "haric"]
    assert "canımı sıkt" in haric
    k = Katman(haric={"KUFUR": [tuple(ifade_normal(h).split()) for h in haric]})
    assert k.uygula(["bu", "durum", "canımı", "sıktı"], ["O", "O", "O", "U-KUFUR"])[0] == ["O"] * 4
    assert k.uygula(["canımı", "sıkma", "siktir", "git"], ["O", "U-KUFUR", "B-KUFUR", "L-KUFUR"])[0] == [
        "O", "O", "B-KUFUR", "L-KUFUR"]
    assert ifade_normal("Canımı Sıktı") == "canimi sikti"


def test_kufur_defolu_kufur_degil(istemci):
    """Göç 0005: hazır listede "defol" kökü "defolu"yu yakalamaz; "defolun" ve "defol git" yakalanır."""
    from flagapi.listeler import Katman, ifade_normal

    with istemci() as c:
        liste = c.get("/api/listeler", params={"tur": "KUFUR"}).json()
    ara = [tuple(ifade_normal(x["ifade"]).split()) for x in liste if x["tip"] == "ara"]
    haric = [tuple(ifade_normal(x["ifade"]).split()) for x in liste if x["tip"] == "haric"]
    assert ("defol",) not in ara and ("defolun",) in ara
    k = Katman(ara={"KUFUR": ara}, haric={"KUFUR": haric})
    assert k.uygula(["ürün", "defolu", "çıktı"], ["O", "O", "O"])[0] == ["O", "O", "O"]
    assert k.uygula(["ürün", "defolu", "çıktı"], ["O", "U-KUFUR", "O"])[0] == ["O", "O", "O"]  # modelin yanlışı
    assert k.uygula(["defolun", "buradan"], ["O", "O"])[0] == ["U-KUFUR", "O"]
    assert k.uygula(["defol", "git"], ["O", "O"])[0] == ["B-KUFUR", "L-KUFUR"]


def test_ara_eslesme_kesisim(istemci):
    """eslesme=cagri: seçilen türlerin hepsi aynı çağrıda; sira: aynı sözde. herhangi: birleşim (varsayılan)."""
    from datetime import datetime

    from flagapi.db import Cagri, Flag

    with istemci() as c:
        with c.app.state.oturum() as s:
            def cagri(cid, flaglar):
                s.add(Cagri(id=cid, dosya_adi=f"{cid}.wav", sha256=cid, yol=f"/yok/{cid}.wav", durum="bitti",
                            olusturma=datetime(2026, 12, 1)))
                for sira, tur in flaglar:
                    s.add(Flag(cagri_id=cid, sira_no=sira, tur=tur, metin="x", kelime_bas=0, kelime_bit=0, bas=0, bit=1,
                               konusmaci="MUSTERI", model_surumu="m"))
            cagri("ikisi_ayni_sira", [(1, "SIKAYET"), (1, "KUFUR")])
            cagri("ikisi_farkli_sira", [(1, "SIKAYET"), (2, "KUFUR")])
            cagri("yalniz_sikayet", [(1, "SIKAYET")])
            s.commit()
        p = [("tur", "SIKAYET"), ("tur", "KUFUR")]
        cag = lambda e: {x["cagri_id"] for x in c.get("/api/ara", params=p + [("eslesme", e)]).json()["sonuclar"]}  # noqa: E731
        assert cag("herhangi") == {"ikisi_ayni_sira", "ikisi_farkli_sira", "yalniz_sikayet"}
        assert cag("cagri") == {"ikisi_ayni_sira", "ikisi_farkli_sira"}
        assert cag("sira") == {"ikisi_ayni_sira"}


def test_uzun_model_surumu_kaydedilir(istemci):
    """Altılı topluluğun sürüm adı ~210 karakter; PostgreSQL'de sütun sınırına takılmamalı (K-047)."""
    class UzunSurumluFlag(SahteFlag):
        surum = "+".join(f"flag-model-kendi-v8{h}" for h in "bcdefg") + ":model-int8.onnx:" + "+".join(["a" * 10] * 6)

    assert len(UzunSurumluFlag.surum) > 200
    with istemci(flag=UzunSurumluFlag()) as c:
        r = c.post("/api/calls", files={"dosya": ("u.wav", ses_uret([(0, 3.5, 1.0)], sure=6, kanal=1))}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        assert c.get(f"/api/calls/{r['cagri_id']}").json()["model_surumu"] == UzunSurumluFlag.surum
