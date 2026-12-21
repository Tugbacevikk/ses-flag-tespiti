"""Kuyruktaki her işi doğru yere yönlendirir ve çağrı analizi dışındaki ağır işleri (görevleri) yürütür.

Kimlik biçimleri (kuyruk.py):
    "<iş>"     ses aşaması (ses → metin; ağır akış)              → Isleyici.isle
    "f:<iş>"   aynı çağrının flag aşaması (metin → flag; hafif)  → Isleyici.flagla
    "g:<görev>" arka plan görevi (hafif akış)                     → Gorevci._gorev

Görev türleri (db.Gorev):
    yeniden_flagle  tek çağrıyı şimdiki flag modeli + listelerle yeniden etiketle (STT çalışmaz)
    hepsini_flagle  eski sürümle işlenmiş (ya da hepsi=True: bütün) bitmiş çağrılar
    liste_uygula    kelime listelerini incelenmemiş bitmiş çağrılara uygula (çağrı listesi API'de, açarken seçilir)
    anlam_onizle    anlamdan bul denemesi (kaydetmeden): GLiNER yalnız işçide çalışır

API yalnız Gorev kaydı açar ve kuyruğa koyar (gorev_ac); işçi ilerlemeyi veritabanına yazar. Görev yeniden teslim
edilirse (işçi çöktü) baştan çalışır: hepsi tekrarlanabilir işlerdir (yeniden flag'leme aynı sonucu verir).
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

from sqlalchemy import func, select

from .db import Cagri, Gorev, Sira

log = logging.getLogger(__name__)
TURLER = ("yeniden_flagle", "hepsini_flagle", "liste_uygula", "anlam_onizle")
ILERLEME_ADIM = 10  # kaç çağrıda bir ilerleme yazılır


def gorev_ac(Oturum, kuyruk, tur: str, parametre: dict | None = None, baslatan: str | None = None,
             ilerleme: dict | None = None) -> str:
    """Görev kaydı + kuyruk. Döner: görev kimliği."""
    if tur not in TURLER:
        raise ValueError(f"bilinmeyen görev: {tur}")
    with Oturum() as s:
        g = Gorev(tur=tur, parametre=parametre or {}, ilerleme=ilerleme or {}, baslatan=baslatan)
        s.add(g)
        s.commit()
        gid = g.id
    kuyruk.ekle("g:" + gid)
    return gid


def gorev_bekle(Oturum, gorev_id: str, sn: float) -> Gorev | None:
    """Görev bitene (ya da hata verene) kadar en çok sn saniye bekler; son kaydı döner."""
    son = time.monotonic() + sn
    bekleme = 0.02
    while True:
        with Oturum() as s:
            g = s.get(Gorev, gorev_id)
            if g is None or g.durum in ("bitti", "hata") or time.monotonic() >= son:
                return g
        time.sleep(bekleme)
        bekleme = min(bekleme * 1.5, 0.5)


def gorev_ozet(g: Gorev) -> dict:
    return {"id": g.id, "tur": g.tur, "durum": g.durum, "ilerleme": g.ilerleme or {}, "sonuc": g.sonuc,
            "hata": g.hata, "baslatan": g.baslatan, "olusturma": g.olusturma.isoformat(),
            "baslangic": g.baslangic.isoformat() if g.baslangic else None,
            "bitis": g.bitis.isoformat() if g.bitis else None}


class Gorevci:
    """Kuyruğun tek geri çağrısı: kimliğe göre ses aşaması, flag aşaması ya da görev.
    kuyruk verilirse iki aşamalı çalışır (ses aşaması bitince flag aşaması kuyruğa girer)."""

    def __init__(self, isleyici, kuyruk=None):
        self.i, self.Oturum = isleyici, isleyici.oturum
        if kuyruk is not None:
            isleyici.sonraki = kuyruk.ekle

    # ------------------------------------------------------------ kuyruk geri çağrıları
    def isle(self, kimlik: str) -> None:
        if kimlik.startswith("f:"):
            self.i.flagla(kimlik[2:])
        elif kimlik.startswith("g:"):
            self._gorev(kimlik[2:])
        else:
            self.i.isle(kimlik)

    def birak(self, kimlik: str, neden: str) -> None:
        if kimlik.startswith("g:"):
            self._bitir(kimlik[2:], hata=neden)
        else:
            self.i.birak(kimlik.removeprefix("f:"), neden)

    # ------------------------------------------------------------ görevler
    def _gorev(self, gorev_id: str) -> None:
        with self.Oturum() as s:
            g = s.get(Gorev, gorev_id)
            if g is None or g.durum in ("bitti", "hata"):
                return
            g.durum, g.deneme, g.baslangic = "calisiyor", g.deneme + 1, datetime.now(UTC)
            s.commit()
            tur, p = g.tur, dict(g.parametre or {})
        try:
            sonuc = getattr(self, "_" + tur)(gorev_id, p)
        except GorevHatasi as e:  # beklenen hata (ör. anlam kapalı): yeniden denenmez
            self._bitir(gorev_id, hata=str(e))
            return
        except Exception as e:
            with self.Oturum() as s:
                g = s.get(Gorev, gorev_id)
                g.hata = f"{type(e).__name__}: {e}"[:2000]
                s.commit()
            raise  # kuyruk yeniden dener; deneme hakkı biterse birak() → hata
        self._bitir(gorev_id, sonuc=sonuc)

    def _bitir(self, gorev_id: str, sonuc: dict | None = None, hata: str | None = None) -> None:
        with self.Oturum() as s:
            g = s.get(Gorev, gorev_id)
            if g is None:
                return
            g.durum = "hata" if hata else "bitti"
            g.sonuc, g.hata, g.bitis = sonuc, (hata or "")[:2000] or None, datetime.now(UTC)
            s.commit()

    def _ilerleme(self, gorev_id: str, **alanlar) -> None:
        with self.Oturum() as s:
            g = s.get(Gorev, gorev_id)
            g.ilerleme = {**(g.ilerleme or {}), **alanlar}
            s.commit()

    def _yeniden_flagle(self, gorev_id: str, p: dict) -> dict:
        return self.i.yeniden_flagle(p["cagri_id"])

    def _toplu(self, gorev_id: str, idler: list[str]) -> dict:
        say = {"toplam": len(idler), "yapilan": 0, "eklenen": 0, "kalkan": 0, "hata": 0}
        self._ilerleme(gorev_id, **say)
        for n, cid in enumerate(idler, 1):
            try:
                x = self.i.yeniden_flagle(cid)
                say["eklenen"] += x["eklenen"]
                say["kalkan"] += x["kalkan"]
            except Exception:  # noqa: BLE001 — bir çağrının hatası diğerlerini durdurmasın
                log.exception("yeniden flag'lenemedi: %s", cid)
                say["hata"] += 1
            say["yapilan"] = n
            if n % ILERLEME_ADIM == 0 or n == len(idler):
                self._ilerleme(gorev_id, **say)
        return say

    def _hepsini_flagle(self, gorev_id: str, p: dict) -> dict:
        with self.Oturum() as s:
            q = select(Cagri.id).where(Cagri.durum == "bitti")
            if not p.get("hepsi"):
                q = q.where((Cagri.model_surumu != self.i.flag.surum) | Cagri.model_surumu.is_(None))
            idler = list(s.scalars(q))
        say = self._toplu(gorev_id, idler)
        return {"model": self.i.flag.surum, "cagri": say["yapilan"], **say}

    def _liste_uygula(self, gorev_id: str, p: dict) -> dict:
        return self._toplu(gorev_id, p.get("idler", []))

    def _anlam_onizle(self, gorev_id: str, p: dict) -> dict:
        return anlam_onizle(self.Oturum, self.i.anlam, p)


class GorevHatasi(Exception):
    """Yeniden denemekle düzelmeyecek görev hatası (ör. anlamdan bul kapalı)."""


def anlam_onizle(Oturum, bulucu, p: dict) -> dict:
    """Kaydetmeden önce anlamdan bul denemesi: son çağrıların cümlelerinde (türün arandığı konuşmacıda, ipucuna
    uyanlarda) modeli çalıştırır; eşiği geçen cümleler, eşik altında kalan yakınlar ve eşik dağılımı.
    p: AnlamOnizleIstegi alanları (tur, tanim, ipucu, kimde, esik, en_cok_cagri, en_cok_cumle, ornek)."""
    from .listeler import aranir, ipucu_bul, ipucu_coz, ipucu_veriden, katman_yukle, tur_kimde

    if not bulucu.acik:
        raise GorevHatasi("anlamdan bul kapalı: sunucuda ANLAM_MODELI ayarlı değil (README)")
    tur = p.get("tur")
    kimde = p.get("kimde") or (tur_kimde(Oturum, tur) if tur else None) or "MUSTERI"
    gruplar = ipucu_coz(p.get("ipucu"))
    katman = katman_yukle(Oturum)
    esik = p.get("esik") or (katman.esik.get(tur) if tur else None) or bulucu.esik
    en_cok_cagri, en_cok_cumle, ornek = p.get("en_cok_cagri", 300), p.get("en_cok_cumle", 300), p.get("ornek", 40)
    adaylar, sayac = [], {"cumle": 0, "ipucu": 0, "haric": 0}
    with Oturum() as s:
        son = (select(Cagri.id).where(Cagri.durum == "bitti").order_by(Cagri.olusturma.desc())
               .limit(en_cok_cagri).subquery())
        taranan = s.scalar(select(func.count()).select_from(son))
        q = (select(Sira.cagri_id, Cagri.dosya_adi, Sira.konusmaci, Sira.kelimeler).join(Cagri, Cagri.id == Sira.cagri_id)
             .where(Sira.cagri_id.in_(select(son.c.id))).order_by(Cagri.olusturma.desc(), Sira.no))
        for cagri_id, dosya, konusmaci, kelimeler in s.execute(q):
            if not kelimeler or not aranir(kimde, konusmaci):
                continue
            sayac["cumle"] += 1
            metin = [k["metin"] for k in kelimeler]
            odak = ipucu_bul(gruplar, metin) if gruplar else []
            if gruplar and not odak:
                continue
            sayac["ipucu"] += 1
            if tur and katman.haric_var(tur, metin):
                sayac["haric"] += 1
                continue
            if len(adaylar) < en_cok_cumle:
                adaylar.append({"cagri_id": cagri_id, "dosya": dosya, "konusmaci": konusmaci,
                                "saniye": kelimeler[odak[0] if odak else 0].get("bas"), "cumle": " ".join(metin),
                                "odak": odak})
    puan = bulucu.puanlar([a["cumle"] for a in adaylar], {"T": p["tanim"].strip()}) if adaylar else []
    for a, x in zip(adaylar, puan):
        a["olasilik"] = x.get("T", 0.0)
    bulunan = [a for a in adaylar if a["olasilik"] >= esik]
    yakin = sorted([a for a in adaylar if esik - 0.15 <= a["olasilik"] < esik], key=lambda a: -a["olasilik"])
    esikler = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]
    # ipucusuz bakıldıysa: modelin ilgili bulduğu (≥ 0,5) cümlelerden dinamik ipucu önerisi
    oneri = None if gruplar else ipucu_veriden([a["cumle"] for a in adaylar if a["olasilik"] >= 0.5],
                                                [a["cumle"] for a in adaylar])
    return {"ipucu_onerisi": oneri, "taranan_cagri": taranan, "taranan_cumle": sayac["cumle"], "ipucuna_uyan": sayac["ipucu"],
            "haric": sayac["haric"], "puanlanan": len(adaylar),
            "kesildi": sayac["ipucu"] - sayac["haric"] > len(adaylar), "esik": esik,
            "bulunan": len(bulunan), "cagri": len({a["cagri_id"] for a in bulunan}),
            "dagilim": {str(e): sum(a["olasilik"] >= e for a in adaylar) for e in esikler},
            "ornekler": [{**a, "bulunur": True} for a in sorted(bulunan, key=lambda a: -a["olasilik"])[:ornek]]
            + [{**a, "bulunur": False} for a in yakin[:max(5, ornek // 4)]]}
