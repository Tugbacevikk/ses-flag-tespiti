"""Bir çağrının analizi: ses → kanal ayrımı → bölütleme → STT → flag modeli → veritabanı."""
from __future__ import annotations

import logging
import sys
import time
from datetime import UTC, datetime

from sqlalchemy import delete

from .ayarlar import KOK, Ayarlar
from .db import Cagri, Flag, Is, Sira
from .flag import FlagMotoru
from .maske import maskele
from .ses import SR, bolutle, gercek_stereo_mu, oku
from .stt import Stt

sys.path.insert(0, str(KOK / "src"))
from bilou import bilou_to_spans  # noqa: E402  (src/bilou.py)

log = logging.getLogger(__name__)


class Isleyici:
    def __init__(self, ayarlar: Ayarlar, oturum_fabrikasi, stt: Stt, flag: FlagMotoru, ayirici=None):
        self.a, self.oturum, self.stt, self.flag = ayarlar, oturum_fabrikasi, stt, flag
        self.ayirici = ayirici
        if ayirici is None and ayarlar.diarizasyon_segment and ayarlar.diarizasyon_gomme:
            from .konusmaci import KonusmaciAyirici
            try:
                self.ayirici = KonusmaciAyirici(ayarlar.diarizasyon_segment, ayarlar.diarizasyon_gomme,
                                                ayarlar.stt_is_parcacigi, ayarlar.diarizasyon_kisi,
                                                ayarlar.diarizasyon_esik)
                log.info("mono kayıtlar için konuşmacı ayırma açık")
            except Exception:  # noqa: BLE001 — model yoksa sistem eskisi gibi çalışsın
                log.exception("konuşmacı ayırma yüklenemedi; mono kayıtlar tek rol olarak işlenecek")

    # -------------------------------------------------------------- kuyruk geri çağrıları
    def isle(self, is_id: str) -> None:
        with self.oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                log.warning("iş yok: %s", is_id)
                return
            cagri = s.get(Cagri, is_.cagri_id)
            if cagri.durum == "bitti":  # aynı iş iki kez teslim edilmiş olabilir
                return
            is_.durum, is_.deneme, is_.baslangic = "isleniyor", is_.deneme + 1, datetime.now(UTC)
            cagri.durum = "isleniyor"
            s.commit()
            yol, cagri_id = cagri.yol, cagri.id
        try:
            siralar, flagler, sure, kanal, sureler = self.analiz(yol)
        except Exception as e:
            with self.oturum() as s:
                is_ = s.get(Is, is_id)
                is_.hata = f"{type(e).__name__}: {e}"[:2000]
                s.commit()
            raise
        with self.oturum() as s:
            s.execute(delete(Flag).where(Flag.cagri_id == cagri_id))  # yeniden işlemede eskiler silinir
            s.execute(delete(Sira).where(Sira.cagri_id == cagri_id))
            cagri, is_ = s.get(Cagri, cagri_id), s.get(Is, is_id)
            for sira in siralar:
                s.add(Sira(cagri_id=cagri_id, **sira))
            for f in flagler:
                s.add(Flag(cagri_id=cagri_id, model_surumu=self.flag.surum, **f))
            cagri.sure, cagri.kanal_sayisi = sure, kanal
            cagri.stt_motoru, cagri.model_surumu = self.stt.ad, self.flag.surum
            cagri.durum, cagri.hata, cagri.bitis = "bitti", None, datetime.now(UTC)
            is_.durum, is_.hata, is_.bitis, is_.sureler = "bitti", None, datetime.now(UTC), sureler
            s.commit()

    def birak(self, is_id: str, neden: str) -> None:
        with self.oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                return
            is_.durum, is_.hata, is_.bitis = "hata", neden[:2000], datetime.now(UTC)
            cagri = s.get(Cagri, is_.cagri_id)
            cagri.durum, cagri.hata = "hata", neden[:2000]
            s.commit()

    # -------------------------------------------------------------- flag aşaması (metin → flag)
    def flag_asamasi(self, ham: list[dict]) -> tuple[list[dict], list[dict]]:
        """Saklanmış metin (sıralar + kelime zamanları) → BILOU etiketleri ve flag'ler.
        Sesten bağımsızdır: yeni flag modeli gelince eski çağrılar sesi yeniden çevirmeden işlenir."""
        etiketler = self.flag.etiketle([[k["metin"] for k in h["kelimeler"]] for h in ham])
        siralar, flagler = [], []
        for no, (h, et) in enumerate(zip(ham, etiketler)):
            temsilci = h["konusmaci"] == "TEMSILCI"
            kel = [{"metin": k["metin"], "bas": k["bas"], "bit": k["bit"]} for k in h["kelimeler"]]
            for k, e in zip(kel, et):
                # kural: temsilci sözleri flag sayılmaz (etiket_kurallari.md). Modelin ham çıktısı
                # hata analizi için "model_etiket"te kalır; görünen etiket O olur.
                k["etiket"] = "O" if temsilci else e
                if temsilci and e != "O":
                    k["model_etiket"] = e
            siralar.append({"no": no, "konusmaci": h["konusmaci"], "kanal": h["kanal"],
                            "bas": kel[0]["bas"], "bit": kel[-1]["bit"], "kelimeler": kel})
            if temsilci:
                continue
            for sp in bilou_to_spans([k["metin"] for k in kel], et):
                flagler.append({"sira_no": no, "tur": sp["tur"], "metin": sp["metin"],
                                "kelime_bas": sp["bas"], "kelime_bit": sp["bit"],
                                "bas": kel[sp["bas"]]["bas"], "bit": kel[sp["bit"]]["bit"],
                                "konusmaci": h["konusmaci"]})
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
            s.execute(delete(Flag).where(Flag.cagri_id == cagri_id))
            for x, yeni in zip(cagri.siralar, siralar):
                x.kelimeler = yeni["kelimeler"]
            for f in flagler:
                s.add(Flag(cagri_id=cagri_id, model_surumu=self.flag.surum, **f))
            cagri.model_surumu = self.flag.surum
            s.commit()
        yeni = {(f["sira_no"], f["kelime_bas"], f["kelime_bit"], f["tur"]) for f in flagler}
        return {"cagri_id": cagri_id, "eski_model": eski_surum, "yeni_model": self.flag.surum,
                "flag": len(flagler), "eklenen": len(yeni - eski), "kalkan": len(eski - yeni),
                "sure_ms": round((time.perf_counter() - t0) * 1000, 1)}

    def _mono_ayirarak(self, ornekler) -> list[dict]:
        """Mono: konuşmacı ayırma → her bölüt STT → rol (temsilci kalıplarından)."""
        from .konusmaci import rolleri_bul

        ham = []
        for b in self.ayirici.ayir(ornekler):
            kelimeler = self.stt.yaz(b.ornekler(ornekler, SR))
            if kelimeler:
                ham.append({"konusmaci_no": b.konusmaci, "kanal": None, "bas": b.bas,
                            "metin": " ".join(k.metin for k in kelimeler),
                            "kelimeler": [{"metin": k.metin, "bas": round(b.bas + k.bas, 3),
                                           "bit": round(b.bas + k.bit, 3)} for k in kelimeler]})
        roller = rolleri_bul(ham)
        for h in ham:
            h["konusmaci"] = roller[h.pop("konusmaci_no")]
            h.pop("metin")
        return ham

    # -------------------------------------------------------------- analiz (ses → metin → flag)
    def analiz(self, yol: str):
        t0 = time.perf_counter()
        ses = oku(yol)
        sure = round(ses.shape[1] / SR, 2)
        stereo = gercek_stereo_mu(ses)
        if stereo:
            kanallar = [(i, self.a.kanal_rolleri[i] if i < len(self.a.kanal_rolleri) else f"KANAL_{i}", ses[i])
                        for i in range(ses.shape[0])]
        else:
            kanallar = [(None, self.a.mono_rol, ses.mean(axis=0))]
        t1 = time.perf_counter()

        # her kanalda konuşma bölütleri → STT; bölüt = konuşma sırası
        ham = []
        kanal_sayisi, ayrildi = len(kanallar), False
        if not stereo and self.ayirici is not None:
            ham = self._mono_ayirarak(kanallar[0][2])
            ayrildi = bool(ham)
            kanallar = [] if ham else kanallar  # ayırma bir şey bulamazsa eski yol
        for kanal_no, rol, ornekler in kanallar:
            for b in bolutle(ornekler):
                kelimeler = self.stt.yaz(b.ornekler(ornekler))
                if kelimeler:
                    ham.append({"konusmaci": rol, "kanal": kanal_no, "bas": b.bas,
                                "kelimeler": [{"metin": k.metin, "bas": round(b.bas + k.bas, 3),
                                               "bit": round(b.bas + k.bit, 3)} for k in kelimeler]})
        ham.sort(key=lambda x: x["bas"])
        maskelenen = sum(maskele(h["kelimeler"]) for h in ham) if self.a.maskeleme else 0
        t2 = time.perf_counter()

        siralar, flagler = self.flag_asamasi(ham)
        t3 = time.perf_counter()
        sureler = {"okuma_sn": round(t1 - t0, 3), "stt_sn": round(t2 - t1, 3), "flag_sn": round(t3 - t2, 3),
                   "toplam_sn": round(t3 - t0, 3), "rtf": round((t3 - t0) / sure, 4) if sure else None,
                   "stereo": stereo, "konusmaci_ayirma": ayrildi, "maskelenen_kelime": maskelenen}
        return siralar, flagler, sure, kanal_sayisi, sureler
