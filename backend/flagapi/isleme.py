"""Bir çağrının analizi: ses → kanal ayrımı → bölütleme → STT → flag modeli → veritabanı."""
from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete

from cekirdek.bilou import bilou_to_spans

from .anlam import bilou_araligi, oyarak_yerlestir
from .ayarlar import Ayarlar
from .db import Cagri, Flag, Inceleme, Is, Sira
from .flag import FlagMotoru, guvenli_etiketle
from .listeler import bilou_etiketleri
from .maske import maskele
from .ses import SR, bolutle, gercek_stereo_mu, oku
from .stt import Stt, bolutleri_yaz

log = logging.getLogger(__name__)

# Hangi sözde hangi flag aranır:
#  - SISTEM (IVR anonsu): hiçbiri (STT anonsu bozunca sahte küfür çıkıyordu).
#  - TEMSİLCİ: yalnız KÜFÜR (stereo ya da mono). "İptal talebinizi aldım", anket sorusu "memnun kaldınız mı"
#    flag değildir; temsilcinin küfrü önemlidir. (08.12: Whisper'la roller ve metin iyileşince mono'da da; önce
#    mono'da hepsi aranıyordu ve anket soruları şikâyet çıkıyordu.) Ayırma bir müşteri sırasını temsilci sanırsa
#    modelin bulduğu flag'ler kaybolmaz: "model_etiket"te saklanır, arayüzde rol Müşteri yapılınca geri gelir.
#  - MÜŞTERİ / bilinmiyor: hepsi.
# Flag'in kimden geldiği "konusmaci" alanında; arayüz temsilci flag'ini ayrıca gösterir.
FLAGSIZ_ROLLER = ("SISTEM",)
YERLESIK_TURLER = {"SIKAYET", "IPTAL", "KUFUR", "IADE"}


def aranan_turler(konusmaci: str, kanal: int | None, ozel: dict[str, str] | None = None) -> set[str] | None:
    """Bu sözde görünür olacak flag türleri; None = hepsi. ozel: arayüzden tanımlanan özel türler → kimde
    (MUSTERI | TEMSILCI | HEPSI; flagapi/listeler.py)."""
    ozel = ozel or {}
    if konusmaci in FLAGSIZ_ROLLER:
        return set()
    if konusmaci == "TEMSILCI":
        return {"KUFUR"} | {t for t, kim in ozel.items() if kim in ("TEMSILCI", "HEPSI")}
    if any(kim == "TEMSILCI" for kim in ozel.values()):  # yalnız temsilcide aranan özel tür müşteride görünmez
        return YERLESIK_TURLER | {t for t, kim in ozel.items() if kim != "TEMSILCI"}
    return None


def _gorunur(etiket: str, turler: set[str] | None) -> bool:
    return etiket != "O" and (turler is None or etiket.split("-", 1)[-1] in turler)
DUZELTME_KARARI = {"flag_sil": "yanlis", "flag_tur": "tur_degisti", "flag_ekle": "eksik", "flag_dogru": "dogru",
                   "konusmaci": "konusmaci"}


def sira_flaglari(no: int, konusmaci: str, kelimeler: list[dict], kanal: int | None = None,
                  onceki: list[dict] | None = None) -> list[dict]:
    """Bir sıranın (görünür) kelime etiketlerinden (BILOU) flag kayıtları. onceki: bir önceki sıranın kelimeleri
    (alt kategori için bağlam)."""
    from .altkategori import alt_kategori
    if aranan_turler(konusmaci, kanal) == set() or not kelimeler:
        return []
    out = []
    for sp in bilou_to_spans([k["metin"] for k in kelimeler], [k.get("etiket", "O") for k in kelimeler]):
        f = {"sira_no": no, "tur": sp["tur"], "metin": sp["metin"], "kelime_bas": sp["bas"], "kelime_bit": sp["bit"],
             "bas": kelimeler[sp["bas"]]["bas"], "bit": kelimeler[sp["bit"]]["bit"], "konusmaci": konusmaci}
        araliktaki = [kelimeler[i] for i in range(sp["bas"], sp["bit"] + 1)]
        if any(k.get("kaynak") == "anlam" for k in araliktaki):
            f["model_surumu"] = "anlam"  # tanımdan, anlamdan bulundu (flagapi/anlam.py, K-031)
        elif any(k.get("kaynak") == "liste" for k in araliktaki):
            f["model_surumu"] = "liste"  # arayüzdeki kelime listesi buldu (flagapi/listeler.py)
        f["alt_kategori"] = alt_kategori(sp["tur"], [k["metin"] for k in araliktaki], [k["metin"] for k in kelimeler],
                                         [k["metin"] for k in (onceki or [])])
        g = [k.get("guven") for k in araliktaki]
        f["guven"] = round(sum(g) / len(g), 3) if g and all(x is not None for x in g) else None
        out.append(f)
    return out


def _kelime(k, kayma: float) -> dict:
    """STT kelimesi → saklanan sözlük (zaman çağrı başına göre); STT güveni varsa "stt_guven"."""
    d = {"metin": k.metin, "bas": round(kayma + k.bas, 3), "bit": round(kayma + k.bit, 3)}
    if getattr(k, "olasilik", None) is not None:
        d["stt_guven"] = k.olasilik
    return d


def kufur_dosyasini_aktar(oturum_fabrikasi, yol: str) -> int:
    """Eski KUFUR_LISTESI dosyasındaki kelimeleri KÜFÜR türünün "aranacaklar" listesine ekler (K-035: sözlük artık
    kelime listesi). Listede olan tekrar eklenmez; arayüzden silinen kelime dosyada durdukça her açılışta geri gelir,
    bu yüzden aktarımdan sonra dosyanın silinmesi önerilir (log uyarır). Döner: eklenen sayısı."""
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

    from .db import ListeIfadesi
    from .listeler import ifade_normal

    yazilislar = []
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        y = " ".join(satir.split("#", 1)[0].split())
        if y:
            yazilislar.append(y)
    eklenen = 0
    with oturum_fabrikasi() as s:
        var = set(s.scalars(select(ListeIfadesi.ifade).where(ListeIfadesi.tur == "KUFUR", ListeIfadesi.tip == "ara")))
        for y in yazilislar:
            n = ifade_normal(y)
            if n and n not in var:
                s.add(ListeIfadesi(tur="KUFUR", tip="ara", ifade=n, yazilis=y, ekleyen="sistem (kufur_listesi)"))
                var.add(n)
                eklenen += 1
        try:
            s.commit()
        except IntegrityError:  # başka bir süreç aynı anda ekledi
            s.rollback()
            eklenen = 0
    if yazilislar:
        log.warning("%s: %d kelime KÜFÜR kelime listesine aktarıldı (%d yeni). Dosya artık gerekmiyor; listeyi "
                    "arayüzden yönetin ve dosyayı silin.", yol, len(yazilislar), eklenen)
    return eklenen


def duzeltme_uygula(sira: dict, islem: str, bas: int | None = None, bit: int | None = None,
                    tur: str | None = None, rol: str | None = None, ozel: dict[str, str] | None = None) -> None:
    """İnsan düzeltmesini bir sıraya uygular (sira: {"konusmaci", "kelimeler"}; yerinde değişir).

    konusmaci : sıranın rolü değişir. Yeni rolde aranmayan türlerin etiketleri "model_etiket"te saklanır;
                rol geri değişince modelin bulduğu flag'ler geri gelir (model yeniden çalışmaz).
    flag_sil  : aralığa değen öbek(ler) kalkar.  flag_tur / flag_ekle: aralık verilen türle etiketlenir
                (değdiği eski öbekler önce kalkar, BILOU bozulmasın).  flag_dogru: değişiklik yok (yalnız kayıt)."""
    kel = [dict(k) for k in sira["kelimeler"]]
    if islem == "konusmaci":
        if not rol:
            raise ValueError("yeni konuşmacı gerekli")
        turler = aranan_turler(rol, sira.get("kanal"), ozel)
        for k in kel:
            ham = k.pop("model_etiket", None) or k.get("etiket", "O")
            k["etiket"] = ham if _gorunur(ham, turler) else "O"
            if ham != "O" and k["etiket"] == "O":
                k["model_etiket"] = ham
        sira["konusmaci"], sira["kelimeler"] = rol, kel
        return
    if bas is None or bit is None or not 0 <= bas <= bit < len(kel):
        raise ValueError(f"kelime aralığı geçersiz ({bas}-{bit}, sırada {len(kel)} kelime var)")
    if islem == "flag_dogru":
        return
    if islem in ("flag_tur", "flag_ekle") and not tur:
        raise ValueError("flag türü gerekli")
    for sp in bilou_to_spans([k["metin"] for k in kel], [k.get("etiket", "O") for k in kel]):
        if sp["bas"] <= bit and sp["bit"] >= bas:
            for j in range(sp["bas"], sp["bit"] + 1):
                kel[j]["etiket"] = "O"
    if islem in ("flag_tur", "flag_ekle"):
        for j in range(bas, bit + 1):
            on = "U" if bas == bit else "B" if j == bas else "L" if j == bit else "I"
            kel[j]["etiket"] = f"{on}-{tur}"
    sira["kelimeler"] = kel


def bilou_onar(etiketler: list[str]) -> list[str]:
    """Bölme/birleştirme sonrası yarım kalan öbekleri düzelt: aynı türden ardışık etiketler tek öbek (B/I/L, U)."""
    out = ["O"] * len(etiketler)
    i = 0
    while i < len(etiketler):
        if etiketler[i] == "O":
            i += 1
            continue
        tur = etiketler[i].split("-", 1)[-1]
        j = i
        while j + 1 < len(etiketler) and etiketler[j + 1] != "O" and etiketler[j + 1].split("-", 1)[-1] == tur \
                and not etiketler[j + 1].startswith(("B-", "U-")):
            j += 1
        if i == j:
            out[i] = f"U-{tur}"
        else:
            out[i], out[j] = f"B-{tur}", f"L-{tur}"
            for k in range(i + 1, j):
                out[k] = f"I-{tur}"
        i = j + 1
    return out


def kelimeleri_onar(kelimeler: list[dict]) -> list[dict]:
    yeni = bilou_onar([k.get("etiket", "O") for k in kelimeler])
    return [{**k, "etiket": e} for k, e in zip(kelimeler, yeni)]


def _inceleme_islemi(i: Inceleme) -> dict | None:
    """Kayıtlı bir incelemeyi (yeniden flag'lemeden sonra tekrar uygulanacak) düzeltme işlemine çevirir."""
    if i.sira_no is None or i.kelime_bas is None or i.kelime_bit is None:
        return None
    islem = {"yanlis": "flag_sil", "tur_degisti": "flag_tur", "eksik": "flag_ekle"}.get(i.karar)
    if islem is None:
        return None
    return {"islem": islem, "sira_no": i.sira_no, "bas": i.kelime_bas, "bit": i.kelime_bit, "tur": i.dogru_tur}


class Isleyici:
    def __init__(self, ayarlar: Ayarlar, oturum_fabrikasi, stt: Stt, flag: FlagMotoru, ayirici=None):
        self.a, self.oturum, self.stt, self.flag = ayarlar, oturum_fabrikasi, stt, flag
        self.ayirici = ayirici
        if ayarlar.kufur_listesi:
            kufur_dosyasini_aktar(oturum_fabrikasi, ayarlar.kufur_listesi)
        self.rol_modeli = None
        self.metin_modeli = None
        if Path(ayarlar.konusmaci_metin_dir, "config.json").exists():
            try:
                from cekirdek.konusmaci_metin import KonusmaciMetinModeli

                self.metin_modeli = KonusmaciMetinModeli(ayarlar.konusmaci_metin_dir)
                log.info("metinden konuşmacı modeli açık: %s", ayarlar.konusmaci_metin_dir)
            except Exception:  # noqa: BLE001
                log.exception("metinden konuşmacı modeli yüklenemedi; yalnız ses + rol kuralları")
        if Path(ayarlar.rol_model_dir, "config.json").exists():
            try:
                from cekirdek.rol_modeli import RolModeli

                self.rol_modeli = RolModeli(ayarlar.rol_model_dir)
                log.info("rol modeli açık: %s", ayarlar.rol_model_dir)
            except Exception:  # noqa: BLE001 — yoksa yalnız kalıplar
                log.exception("rol modeli yüklenemedi; roller yalnız kalıplarla bulunacak")
        if ayirici is None and ayarlar.diarizasyon_segment and ayarlar.diarizasyon_gomme:
            from .konusmaci import KonusmaciAyirici
            try:
                self.ayirici = KonusmaciAyirici(ayarlar.diarizasyon_segment, ayarlar.diarizasyon_gomme,
                                                ayarlar.stt_is_parcacigi, ayarlar.diarizasyon_kisi,
                                                ayarlar.diarizasyon_esik, ayarlar.diarizasyon_yumusat,
                                                ayarlar.diarizasyon_en_az_iki)
                log.info("mono kayıtlar için konuşmacı ayırma açık")
            except Exception:  # noqa: BLE001 — model yoksa sistem eskisi gibi çalışsın
                log.exception("konuşmacı ayırma yüklenemedi; mono kayıtlar tek rol olarak işlenecek")
        from .anlam import AnlamBulucu

        self.anlam = AnlamBulucu(ayarlar.anlam_modeli, ayarlar.anlam_esik, yontem=ayarlar.anlam_yontem)
        self.temsilci_tanima = None
        self.sonraki = None  # kuyruk modunda: flag aşamasını kuyruğa koyan geri çağrı (gorevler.Gorevci bağlar)
        self._yerel = threading.local()  # iş parçacığı başına ölçüm (birden çok işçi aynı İşleyici'yi paylaşır)
        if ayarlar.temsilci_sesleri and ayarlar.diarizasyon_gomme:
            try:
                from .temsilci_ses import TemsilciTanima

                t = TemsilciTanima.klasorden(ayarlar.temsilci_sesleri, ayarlar.diarizasyon_gomme,
                                             ayarlar.temsilci_ses_esik, ayarlar.stt_is_parcacigi)
                self.temsilci_tanima = t if t.ornekler else None  # boş klasör: kapalı (boşuna gömme hesaplanmasın)
            except Exception:  # noqa: BLE001 — örnekler okunamazsa eski yol
                log.exception("temsilci sesleri yüklenemedi; roller kalıp ve modellerle bulunacak")

    # -------------------------------------------------------------- kuyruk geri çağrıları
    def _canli_tazele(self) -> None:
        """Arayüzden değiştirilen canlı ayarlar (flagapi/canli_ayar.py): eşikler, filtre, ses saklama."""
        from .canli_ayar import tazele

        tazele(self.a, self.oturum)
        if getattr(self, "anlam", None) is not None:
            self.anlam.esik = self.a.anlam_esik

    def isle(self, is_id: str) -> None:
        """Ses aşaması. self.sonraki tanımlıysa (kuyruk modu) iki aşamalıdır: ses → metin kaydedilir, flag aşaması
        ayrı iş olarak kuyruğa konur ("f:<iş>", hafif akış; flagla()). Tanımlı değilse tek seferde biter."""
        self._canli_tazele()
        with self.oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                log.warning("iş yok: %s", is_id)
                return
            cagri = s.get(Cagri, is_.cagri_id)
            if cagri.durum == "bitti":  # aynı iş iki kez teslim edilmiş olabilir
                return
            if is_.durum == "flag_sirada" and self.sonraki is not None:
                # ses aşaması bitmiş, flag mesajı yolda kaybolmuş olabilir (çökme): sesi yeniden çevirmeden ilerle
                self.sonraki("f:" + is_id)
                return
            is_.durum, is_.deneme, is_.baslangic = "isleniyor", is_.deneme + 1, datetime.now(UTC)
            cagri.durum = "isleniyor"
            s.commit()
            yol, cagri_id = cagri.yol, cagri.id
        try:
            if self.sonraki is None:
                siralar, flagler, sure, kanal, sureler = self.analiz(yol)
            else:
                ham, sure, kanal, sureler = self.ses_asamasi(yol)
        except Exception as e:
            with self.oturum() as s:
                is_ = s.get(Is, is_id)
                is_.hata = f"{type(e).__name__}: {e}"[:2000]
                s.commit()
            raise
        if self.sonraki is not None:
            with self.oturum() as s:
                s.execute(delete(Flag).where(Flag.cagri_id == cagri_id))
                s.execute(delete(Sira).where(Sira.cagri_id == cagri_id))
                cagri, is_ = s.get(Cagri, cagri_id), s.get(Is, is_id)
                for no, h in enumerate(ham):  # maskelenmiş metin; etiketler flag aşamasında
                    s.add(Sira(cagri_id=cagri_id, no=no, konusmaci=h["konusmaci"], kanal=h["kanal"],
                               bas=h["kelimeler"][0]["bas"], bit=h["kelimeler"][-1]["bit"], kelimeler=h["kelimeler"]))
                cagri.sure, cagri.kanal_sayisi, cagri.stt_motoru = sure, kanal, self.stt.ad
                if sureler.get("temsilci_ses"):
                    cagri.ek_bilgi = {**(cagri.ek_bilgi or {}), "temsilci": sureler["temsilci_ses"]["ad"]}
                is_.durum, is_.sureler = "flag_sirada", sureler
                s.commit()
            self._sesi_birak(yol)
            self.sonraki("f:" + is_id)
            return
        self._kaydet(is_id, cagri_id, siralar, flagler, sure, kanal, sureler)
        self._sesi_birak(yol)

    def _kaydet(self, is_id, cagri_id, siralar, flagler, sure, kanal, sureler, stt_ad: str | None = None) -> None:
        with self.oturum() as s:
            s.execute(delete(Flag).where(Flag.cagri_id == cagri_id))  # yeniden işlemede eskiler silinir
            s.execute(delete(Sira).where(Sira.cagri_id == cagri_id))
            cagri, is_ = s.get(Cagri, cagri_id), s.get(Is, is_id)
            for sira in siralar:
                s.add(Sira(cagri_id=cagri_id, **sira))
            for f in flagler:
                s.add(Flag(cagri_id=cagri_id, **{"model_surumu": self.flag.surum, **f}))
            cagri.sure, cagri.kanal_sayisi = sure, kanal
            cagri.stt_motoru, cagri.model_surumu = stt_ad or self.stt.ad, self.flag.surum
            if sureler.get("temsilci_ses"):  # tanınan temsilci çağrı bilgisine (Flag Arama'da, raporda görünür)
                cagri.ek_bilgi = {**(cagri.ek_bilgi or {}), "temsilci": sureler["temsilci_ses"]["ad"]}
            cagri.durum, cagri.hata, cagri.bitis = "bitti", None, datetime.now(UTC)
            is_.durum, is_.hata, is_.bitis, is_.sureler = "bitti", None, datetime.now(UTC), sureler
            s.commit()

    def flagla(self, is_id: str) -> None:
        """Flag aşaması (hafif): ses aşamasının kaydettiği metin → etiketler ve flag'ler; çağrı biter."""
        t0 = time.perf_counter()
        with self.oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                log.warning("iş yok: %s", is_id)
                return
            cagri = s.get(Cagri, is_.cagri_id)
            if cagri.durum == "bitti":
                return
            ham = [{"konusmaci": x.konusmaci, "kanal": x.kanal, "kelimeler": x.kelimeler} for x in cagri.siralar]
        self._yerel.flag_ayrinti = {}
        siralar, flagler = self.flag_asamasi(ham) if ham else ([], [])
        flag_sn = round(time.perf_counter() - t0, 3)
        with self.oturum() as s:
            is_, cagri = s.get(Is, is_id), s.get(Cagri, s.get(Is, is_id).cagri_id)
            sureler = dict(is_.sureler or {})
            sureler["flag_sn"] = flag_sn
            sureler.update(self._yerel.flag_ayrinti)
            sureler["toplam_sn"] = round(sureler.get("toplam_sn", 0) + flag_sn, 3)
            if cagri.sure:
                sureler["rtf"] = round(sureler["toplam_sn"] / cagri.sure, 4)
            cagri_id, sure, kanal, stt_ad = cagri.id, cagri.sure, cagri.kanal_sayisi, cagri.stt_motoru
        # flag işçisinde ses modeli yok: çağrıyı metne çeviren motorun adı korunur
        self._kaydet(is_id, cagri_id, siralar, flagler, sure, kanal, sureler, stt_ad)

    def _sesi_birak(self, yol: str) -> None:
        """SES_SAKLA kapalıysa (varsayılan) ses dosyası analizden sonra silinir; sonuç veritabanında kalır."""
        if not self.a.ses_sakla:
            Path(yol).unlink(missing_ok=True)

    def birak(self, is_id: str, neden: str) -> None:
        with self.oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                return
            is_.durum, is_.hata, is_.bitis = "hata", neden[:2000], datetime.now(UTC)
            cagri = s.get(Cagri, is_.cagri_id)
            cagri.durum, cagri.hata = "hata", neden[:2000]
            cagri.analiz_anahtari = None  # aynı dosya yeniden yüklenebilsin
            yol = cagri.yol
            s.commit()
        self._sesi_birak(yol)  # son deneme de başarısız: ses yine tutulmaz

    # -------------------------------------------------------------- flag aşaması (metin → flag)
    def liste_katmani(self):
        """Arayüzdeki kelime listeleri; her analizde veritabanından okunur (değişiklik hemen geçerli)."""
        from .listeler import Katman, esnek_ayarla, katman_yukle
        try:
            return esnek_ayarla(katman_yukle(self.oturum), self.a)
        except Exception:  # noqa: BLE001 — liste okunamazsa analiz yine model + sözlükle biter
            log.exception("kelime listeleri okunamadı; yalnız model ve sözlük")
            return Katman()

    def anlam_isit(self) -> threading.Thread | None:
        """Anlam modelini (GLiNER) arka planda önceden yükler: tanımlı özel tür varsa ilk çağrı ~15 sn beklemesin
        (işlemci ölçümü 18.12: ilk çağrıda anlamdan bul p95 15 sn, sonrakilerde ~0). Tanım yoksa yüklemez (bellek)."""
        if not self.anlam.acik:
            return None
        try:
            from sqlalchemy import select

            from .db import FlagTuruKaydi

            with self.oturum() as s:
                if s.scalars(select(FlagTuruKaydi.kod).where(FlagTuruKaydi.tanim.is_not(None)).limit(1)).first() is None:
                    return None
        except Exception:  # noqa: BLE001 — ısınma hiçbir zaman açılışı bozmasın
            log.exception("anlam modeli ısınma denetimi yapılamadı")
            return None
        t = threading.Thread(target=self.anlam._yukle, name="anlam-isinma", daemon=True)
        t.start()
        return t

    def anlam_sonuclari(self, ham: list[dict], katman) -> list[dict[str, float]]:
        """Her sıra için anlamdan bulunan özel türler (tür → olasılık). Yalnız tanımı olan ve o konuşmacıda aranan
        türler; kapalıysa ya da hata olursa boş (analiz model + listeyle biter)."""
        from .listeler import aranir

        bos: list[dict[str, float]] = [{} for _ in ham]
        if not katman.tanim or not self.anlam.acik:
            return bos
        def uygun(t: str, h: dict) -> bool:  # tür bu konuşmacıda aranır ve (varsa) ipucu kelimesi cümlede geçer
            return (aranir(katman.kimde.get(t, "MUSTERI"), h["konusmaci"])
                    and katman.ipucu_var(t, [k["metin"] for k in h["kelimeler"]]))

        adaylar = [i for i, h in enumerate(ham) if h["kelimeler"] and any(uygun(t, h) for t in katman.tanim)]
        if not adaylar:
            return bos
        try:
            sonuc = self.anlam.bul([" ".join(k["metin"] for k in ham[i]["kelimeler"]) for i in adaylar], katman.tanim,
                                   katman.esik)
        except Exception:  # noqa: BLE001
            log.exception("anlamdan bul çalışmadı; bu analiz model + listeyle bitiyor")
            return bos
        for i, o in zip(adaylar, sonuc):
            bos[i] = {t: p for t, p in o.items() if uygun(t, ham[i])}
        return bos

    def flag_asamasi(self, ham: list[dict]) -> tuple[list[dict], list[dict]]:
        """Saklanmış metin (sıralar + kelime zamanları) → BILOU etiketleri ve flag'ler.
        Sesten bağımsızdır: yeni flag modeli gelince eski çağrılar sesi yeniden çevirmeden işlenir."""
        self._canli_tazele()
        cumleler = [[k["metin"] for k in h["kelimeler"]] for h in ham]
        t_model = time.perf_counter()
        etiketler, guvenler = guvenli_etiketle(self.flag, cumleler, [[]] + cumleler[:-1])  # bağlam: bir önceki sıra
        t_model = time.perf_counter() - t_model
        filtrelenen: dict[int, list[str]] = {}
        if self.a.olumsuzluk_filtresi:  # "iptal etmek istemiyorum": modelin flag'i kalkar (cekirdek/olumsuzluk.py)
            from cekirdek.olumsuzluk import filtrele

            for n, (c, et) in enumerate(zip(cumleler, etiketler)):
                yeni, kalkan = filtrele(c, et)
                if kalkan:
                    filtrelenen[n], etiketler[n] = list(et), yeni
        katman = self.liste_katmani()
        t_anlam = time.perf_counter()
        anlam = self.anlam_sonuclari(ham, katman)
        # aşama ayrıntısı (işlemci ölçümü için): flag modeli ve anlamdan bul; kalan flag süresi liste + birleştirme
        self._yerel.flag_ayrinti = {"flag_model_sn": round(t_model, 3),
                                    "anlam_sn": round(time.perf_counter() - t_anlam, 3)}
        siralar, flagler = [], []
        for no, (h, et, gv) in enumerate(zip(ham, etiketler, guvenler)):
            turler = aranan_turler(h["konusmaci"], h["kanal"], katman.kimde)
            kel = [{"metin": k["metin"], "bas": k["bas"], "bit": k["bit"]} for k in h["kelimeler"]]
            for j, (k, eski, g, e) in enumerate(zip(kel, h["kelimeler"], gv, et)):
                if eski.get("stt_guven") is not None:  # STT'nin kelime güveni (Whisper) korunur
                    k["stt_guven"] = eski["stt_guven"]
                if g is not None and e != "O":  # flag modelinin güveni yalnız flag'li kelimede saklanır
                    k["guven"] = g
                if no in filtrelenen and filtrelenen[no][j] != e:
                    k["olumsuz_filtre"] = filtrelenen[no][j]  # filtrenin kaldırdığı model etiketi (hata analizi)
            if not katman.bos:  # arayüzdeki kelime listeleri (yeniden eğitim gerekmez)
                # bu konuşmacıda görünmeyecek model etiketi (ör. temsilci satırında İPTAL) listeyi engellemesin:
                # liste onları yokmuş gibi görür; liste bir şey eklemediyse gizli etiket hata analizi için geri konur
                gizli = {i: e for i, e in enumerate(et) if e != "O" and not _gorunur(e, turler)}
                once = et
                yeni, eklenen, kalkan = katman.uygula([k["metin"] for k in kel],
                                                      ["O" if i in gizli else e for i, e in enumerate(et)])
                et = [gizli[i] if i in gizli and i not in eklenen else e for i, e in enumerate(yeni)]
                for i in eklenen:
                    kel[i]["kaynak"] = "liste"
                for i in kalkan:
                    kel[i]["liste_haric"] = once[i]  # hariç listesi yüzünden kalkan etiket (hata analizi için)
                    kel[i].pop("kaynak", None)
                    kel[i].pop("guven", None)
            for tur, p in sorted(anlam[no].items(), key=lambda x: -x[1]):  # anlamdan bul (yalnız özel türler)
                if any(e.endswith(f"-{tur}") for e in et) or katman.haric_var(tur, [k["metin"] for k in kel]):
                    continue  # tür bu cümlede zaten var (liste) ya da hariç ifadesi geçiyor
                odak = katman.ipucu_odak(tur, [k["metin"] for k in kel])
                # ipucunun geçtiği bölüm ("başka ... geçeceğim") flag'in kendisi olur; orada başka bir türün flag'i
                # varsa o flag kalan kısmıyla sürer. Olmuyorsa (o tür kaybolurdu) en yakın etiketsiz bölüme konur.
                ortada = odak and any(et[i] != "O" for i in range(odak[0], odak[-1] + 1))
                if ortada and odak[-1] == odak[0]:
                    # tek ipucu kelimesi başka bir flag'in içinde ("[İADE paramı geri verin]"): tek kelimelik oyma
                    # anlamsız bir flag ("paramı") verir ve öbür flag'i keser; tür bu cümleye konmaz (22.12 ölçümü)
                    continue
                yeni = oyarak_yerlestir(et, odak[0], odak[-1], tur) if ortada else None
                if yeni is not None:
                    ara = (odak[0], odak[-1])
                    for i, (e0, e1) in enumerate(zip(et, yeni)):  # yeri değişen eski flag kelimeleri
                        if e0 != e1 and not (ara[0] <= i <= ara[1]) and e1 == "O":
                            kel[i].pop("kaynak", None)
                            kel[i].pop("guven", None)
                    et = yeni
                else:
                    ara = bilou_araligi(et, odak)
                    if ara is None:
                        continue
                    et = et[:ara[0]] + bilou_etiketleri(ara[0], ara[1], tur) + et[ara[1] + 1:]
                for i in range(ara[0], ara[1] + 1):
                    kel[i]["kaynak"], kel[i]["guven"] = "anlam", p
            if katman.celisen:  # çelişen tür kuralı: ör. Teşekkür + Şikâyet aynı sözde → alaycı, Teşekkür kalkar
                et, kalkan = katman.celiskiyi_kaldir(et, lambda e: _gorunur(e, turler))
                for i in kalkan:
                    kel[i]["celiski"] = kel[i].pop("kaynak", None) or "model"  # hata analizi: neyin kaldırıldığı
                    kel[i].pop("guven", None)
            for k, e in zip(kel, et):
                # anons sözleri flag sayılmaz. Modelin ham çıktısı hata analizi için "model_etiket"te kalır.
                k["etiket"] = e if _gorunur(e, turler) else "O"
                if k["etiket"] != e:
                    k["model_etiket"] = e
            siralar.append({"no": no, "konusmaci": h["konusmaci"], "kanal": h["kanal"],
                            "bas": kel[0]["bas"], "bit": kel[-1]["bit"], "kelimeler": kel})
            flagler.extend(sira_flaglari(no, h["konusmaci"], kel, h["kanal"], siralar[-2]["kelimeler"] if no else None))
        return siralar, flagler

    def yeniden_flagle(self, cagri_id: str) -> dict:
        """Saklanmış metni şimdiki flag modeliyle yeniden etiketler (STT tekrar çalışmaz)."""
        t0 = time.perf_counter()
        with self.oturum() as s:
            cagri = s.get(Cagri, cagri_id)
            if cagri is None or cagri.durum != "bitti":
                raise ValueError("çağrı yok ya da analizi bitmemiş")
            eski_surum = cagri.model_surumu
            eski = {(f.sira_no, f.kelime_bas, f.kelime_bit, f.tur) for f in cagri.flagler}
            ham = [{"konusmaci": x.konusmaci, "kanal": x.kanal, "kelimeler": x.kelimeler} for x in cagri.siralar]
            siralar, flagler = self.flag_asamasi(ham)
            # insan düzeltmeleri yeni modelin çıktısının üstüne yeniden uygulanır (elle silinen flag geri gelmez)
            incelemeler = s.query(Inceleme).filter(Inceleme.cagri_id == cagri_id).order_by(Inceleme.id).all()
            islemler = [x for x in map(_inceleme_islemi, incelemeler) if x]
            if islemler:
                for d in islemler:
                    if d["sira_no"] < len(siralar):
                        try:
                            duzeltme_uygula(siralar[d.pop("sira_no")], **d)
                        except ValueError:
                            log.warning("düzeltme uygulanamadı: %s", d)
                flagler = [f for j, x in enumerate(siralar)
                           for f in sira_flaglari(x["no"], x["konusmaci"], x["kelimeler"], x["kanal"],
                                                  siralar[j - 1]["kelimeler"] if j else None)]
            s.execute(delete(Flag).where(Flag.cagri_id == cagri_id))
            for x, yeni in zip(cagri.siralar, siralar):
                x.kelimeler = yeni["kelimeler"]
            for f in flagler:
                s.add(Flag(cagri_id=cagri_id, **{"model_surumu": self.flag.surum, **f}))
            cagri.model_surumu = self.flag.surum
            s.commit()
        yeni = {(f["sira_no"], f["kelime_bas"], f["kelime_bit"], f["tur"]) for f in flagler}
        return {"cagri_id": cagri_id, "eski_model": eski_surum, "yeni_model": self.flag.surum,
                "flag": len(flagler), "eklenen": len(yeni - eski), "kalkan": len(eski - yeni),
                "sure_ms": round((time.perf_counter() - t0) * 1000, 1)}

    def _mono_ayirarak(self, ornekler) -> list[dict]:
        """Mono: konuşmacı ayırma → (birleşik bölüt) STT → söz sırası parçalarına böl → rol (kalıp + küme +
        rol modeli) → aynı roldeki ardışık parçaları birleştir."""
        from .konusmaci import (
            birlestir,
            kelimelerden_siralar,
            metinle_birlestir,
            parcalara_bol,
            rolleri_ata,
            rolleri_karar,
            sira_birlestir,
        )

        t = time.perf_counter()
        ham_bol = self.ayirici.ham_ayir(ornekler) if hasattr(self.ayirici, "ham_ayir") else self.ayirici.ayir(ornekler)
        self._yerel.ayirma_sn = round(time.perf_counter() - t, 3)
        birlesik = []
        bolutler = birlestir(ham_bol)
        for b, kelimeler in zip(bolutler, bolutleri_yaz(self.stt, ornekler, [(b.bas, b.bit) for b in bolutler])):
            if kelimeler:
                birlesik.append({"konusmaci_no": b.konusmaci, "kanal": None, "bas": b.bas,
                                 "metin": " ".join(k.metin for k in kelimeler),
                                 "kelimeler": [_kelime(k, b.bas) for k in kelimeler]})
        parcalar = parcalara_bol(birlesik, ham_bol)
        ses_rolleri, self._yerel.temsilci = {}, None
        if self.temsilci_tanima is not None and ham_bol:
            ses_rolleri, self._yerel.temsilci = self.temsilci_tanima.roller(
                self.temsilci_tanima.kumeleri_tani(ornekler, ham_bol))
        if ses_rolleri:  # temsilcinin sesi tanındı: rol TANIMA ile (anons satırları yine kalıptan SISTEM)
            roller = ["SISTEM" if k == "SISTEM" else ses_rolleri.get(p["konusmaci_no"], k)
                      for p, k in zip(parcalar, rolleri_ata(parcalar))]
        else:
            roller = rolleri_karar(parcalar, rolleri_ata(parcalar), self.rol_modeli, self.a.rol_esik)
        for p, rol in zip(parcalar, roller):
            p["konusmaci"] = rol
        if self.metin_modeli is None or ses_rolleri:
            return sira_birlestir(parcalar)
        # kelime düzeyi: sesin kararı + metin modelinin kararı (sınır kayması ve karışan roller düzelir)
        kel = sorted(((k, p["konusmaci"]) for p in parcalar for k in p["kelimeler"]), key=lambda x: x[0]["bas"])
        kelimeler = [k for k, _ in kel]
        olasilik = self.metin_modeli.olasiliklar([k["metin"] for k in kelimeler])
        roller = metinle_birlestir(kelimeler, [r for _, r in kel], olasilik, self.a.konusmaci_metin_agirlik)
        return kelimelerden_siralar(kelimeler, roller)

    # -------------------------------------------------------------- ses aşaması (ses → metin)
    def ses_asamasi(self, yol: str):
        """Ses → konuşma sıraları (maskelenmiş kelimeler, etiketsiz). Döner: (ham, süre, kanal sayısı, süreler)."""
        t0 = time.perf_counter()
        ses = oku(yol, self.a.max_sure_dk * 60)
        sure = round(ses.shape[1] / SR, 2)
        stereo = gercek_stereo_mu(ses)
        if stereo:
            kanallar = [(i, self.a.kanal_rolleri[i] if i < len(self.a.kanal_rolleri) else f"KANAL_{i}", ses[i])
                        for i in range(ses.shape[0])]
        else:
            kanallar = [(None, self.a.mono_rol, ses.mean(axis=0))]
        atlanan = None
        if stereo and getattr(self.a, "temsilci_kanali_atla", False) and any(k[1] != "TEMSILCI" for k in kanallar):
            atlanan = [k[0] for k in kanallar if k[1] == "TEMSILCI"]
            kanallar = [k for k in kanallar if k[1] != "TEMSILCI"]  # kapasite: yalnız müşteri yazıya çevrilir
        t1 = time.perf_counter()

        # her kanalda konuşma bölütleri → STT; bölüt = konuşma sırası
        ham = []
        self._yerel.ayirma_sn, self._yerel.temsilci = 0.0, None
        kanal_sayisi, ayrildi = len(kanallar), False
        if not stereo and self.ayirici is not None:
            ham = self._mono_ayirarak(kanallar[0][2])
            ayrildi = bool(ham)
            kanallar = [] if ham else kanallar  # ayırma bir şey bulamazsa eski yol
        for kanal_no, rol, ornekler in kanallar:
            bolutler = bolutle(ornekler)
            for b, kelimeler in zip(bolutler, bolutleri_yaz(self.stt, ornekler, [(b.bas, b.bit) for b in bolutler])):
                if kelimeler:
                    ham.append({"konusmaci": rol, "kanal": kanal_no, "bas": b.bas,
                                "kelimeler": [_kelime(k, b.bas) for k in kelimeler]})
        ham.sort(key=lambda x: x["bas"])
        maskelenen = sum(maskele(h["kelimeler"]) for h in ham) if self.a.maskeleme else 0
        t2 = time.perf_counter()
        sureler = {"okuma_sn": round(t1 - t0, 3), "stt_sn": round(t2 - t1, 3),
                   "konusmaci_ayirma_sn": self._yerel.ayirma_sn, "toplam_sn": round(t2 - t0, 3),
                   "stereo": stereo, "konusmaci_ayirma": ayrildi, "maskelenen_kelime": maskelenen}
        if atlanan:
            sureler["atlanan_kanal"] = atlanan
        if self._yerel.temsilci:
            sureler["temsilci_ses"] = self._yerel.temsilci
        return ham, sure, kanal_sayisi, sureler

    # -------------------------------------------------------------- analiz (ses → metin → flag)
    def analiz(self, yol: str):
        """Tek seferde: ses aşaması + flag aşaması."""
        ham, sure, kanal_sayisi, sureler = self.ses_asamasi(yol)
        t2 = time.perf_counter()
        self._yerel.flag_ayrinti = {}
        siralar, flagler = self.flag_asamasi(ham)
        flag_sn = round(time.perf_counter() - t2, 3)
        sureler["flag_sn"] = flag_sn
        sureler.update(self._yerel.flag_ayrinti)
        sureler["toplam_sn"] = round(sureler["toplam_sn"] + flag_sn, 3)
        sureler["rtf"] = round(sureler["toplam_sn"] / sure, 4) if sure else None
        return siralar, flagler, sure, kanal_sayisi, sureler
