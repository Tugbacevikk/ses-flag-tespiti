"""Ayarları dışa / içe aktarma (özel türler, anlamdan bul ayarları, kelime listeleri)."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from sqlalchemy import delete, select

from ..db import FlagTuruKaydi, ListeIfadesi
from .eslesme import KIMDE, TIPLER, YERLESIK, ifade_normal
from .katman import celisen_coz

# ------------------------------------------------------------------ ayarları dışa / içe aktarma
log = logging.getLogger("flagapi.isleme")  # küfür dosyası aktarım uyarısı eskisi gibi bu adla
AYAR_BICIMI = "ses-flag-ayarlar"
AYAR_SURUMU = 1


def ayarlari_disa_aktar(oturum_fabrikasi) -> dict:
    """Özel flag türleri (anlamdan bul ayarlarıyla) ve bütün kelime listeleri (yerleşik türlerinkiler dahil): bir
    sunucudan ötekine (test → canlı) taşımak ya da yedeklemek için."""
    from datetime import UTC, datetime

    with oturum_fabrikasi() as s:
        turler = [{"kod": t.kod, "ad": t.ad, "renk": t.renk, "kimde": t.kimde, "aktif": t.aktif, "tanim": t.tanim,
                   "ipucu": t.ipucu, "anlam_esik": t.anlam_esik, "celisen": celisen_coz(t.celisen)}
                  for t in s.scalars(select(FlagTuruKaydi).order_by(FlagTuruKaydi.kod))]
        listeler: dict[str, dict[str, list[str]]] = {}
        for x in s.scalars(select(ListeIfadesi).order_by(ListeIfadesi.tur, ListeIfadesi.tip, ListeIfadesi.id)):
            listeler.setdefault(x.tur, {t: [] for t in TIPLER})[x.tip].append(x.yazilis)
    return {"bicim": AYAR_BICIMI, "surum": AYAR_SURUMU, "olusturma": datetime.now(UTC).isoformat(timespec="seconds"),
            "turler": turler, "listeler": listeler}


def ayarlari_ice_aktar(oturum_fabrikasi, veri: dict, mod: str = "birlestir", ekleyen: str | None = None) -> dict:
    """mod "birlestir": var olanlar korunur, yeni tür ve ifadeler eklenir, dosyadaki türlerin ayarları güncellenir.
    mod "degistir": önce bütün özel türler ve bütün liste ifadeleri silinir, dosyadaki hâl kurulur.
    Hatalı dosyada hiçbir şey değişmez (ValueError). Döner: sayılar."""
    if not isinstance(veri, dict) or veri.get("bicim") != AYAR_BICIMI:
        raise ValueError("bu dosya bir ayar dosyası değil (bicim: ses-flag-ayarlar olmalı)")
    if int(veri.get("surum", 0)) > AYAR_SURUMU:
        raise ValueError(f"ayar dosyası daha yeni bir sürümden ({veri.get('surum')}); önce sistemi güncelleyin")
    if mod not in ("birlestir", "degistir"):
        raise ValueError("mod: birlestir ya da degistir")
    turler = veri.get("turler") or []
    listeler = veri.get("listeler") or {}
    kodlar = set(YERLESIK)
    for t in turler:  # önce hepsini doğrula: yarım içe aktarma olmasın
        kod = str(t.get("kod", ""))
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,15}", kod) or kod in YERLESIK:
            raise ValueError(f"geçersiz tür kodu: {kod!r}")
        if t.get("kimde", "MUSTERI") not in KIMDE or not str(t.get("ad", "")).strip():
            raise ValueError(f"{kod}: ad boş ya da kimde geçersiz")
        e = t.get("anlam_esik")
        if e is not None and not 0.3 <= float(e) <= 0.99:
            raise ValueError(f"{kod}: anlam eşiği 0,3–0,99 arasında olmalı")
        kodlar.add(kod)
    for tur, tipler in listeler.items():
        if tur not in kodlar and mod == "degistir":
            raise ValueError(f"listede tanımsız tür: {tur}")
        if not isinstance(tipler, dict) or set(tipler) - set(TIPLER):
            raise ValueError(f"{tur}: liste tipleri {TIPLER} olmalı")
        for ifade in (x for v in tipler.values() for x in v):
            if not ifade_normal(str(ifade)) or len(str(ifade)) > 200:
                raise ValueError(f"{tur}: geçersiz ifade {str(ifade)[:40]!r}")
    say = {"tur_eklenen": 0, "tur_guncellenen": 0, "ifade_eklenen": 0, "ifade_atlanan": 0, "silinen_tur": 0,
           "silinen_ifade": 0}
    with oturum_fabrikasi() as s:
        if mod == "degistir":
            say["silinen_ifade"] = s.execute(delete(ListeIfadesi)).rowcount or 0
            say["silinen_tur"] = s.execute(delete(FlagTuruKaydi)).rowcount or 0
        var_turler = {t.kod: t for t in s.scalars(select(FlagTuruKaydi))}
        for t in turler:
            alanlar = {"ad": str(t["ad"]).strip()[:64], "renk": t.get("renk"), "kimde": t.get("kimde", "MUSTERI"),
                       "aktif": bool(t.get("aktif", True)), "tanim": t.get("tanim") or None,
                       "ipucu": t.get("ipucu") or None, "anlam_esik": t.get("anlam_esik"),
                       "celisen": ",".join(x for x in (t.get("celisen") or []) if isinstance(x, str)
                                           and re.fullmatch(r"[A-Z][A-Z0-9_]{1,15}", x) and x != t["kod"]) or None}
            if t["kod"] in var_turler:
                for k, v in alanlar.items():
                    setattr(var_turler[t["kod"]], k, v)
                say["tur_guncellenen"] += 1
            else:
                s.add(FlagTuruKaydi(kod=t["kod"], olusturan=ekleyen, **alanlar))
                say["tur_eklenen"] += 1
        s.flush()
        gecerli = set(YERLESIK) | set(s.scalars(select(FlagTuruKaydi.kod)))
        var = {(x.tur, x.tip, x.ifade) for x in s.scalars(select(ListeIfadesi))}
        for tur, tipler in listeler.items():
            if tur not in gecerli:
                say["ifade_atlanan"] += sum(len(v) for v in tipler.values())
                continue
            for tip, ifadeler in tipler.items():
                for yazilis in ifadeler:
                    anahtar = (tur, tip, ifade_normal(str(yazilis)))
                    if anahtar in var:
                        say["ifade_atlanan"] += 1
                        continue
                    var.add(anahtar)
                    s.add(ListeIfadesi(tur=tur, tip=tip, ifade=anahtar[2], yazilis=str(yazilis).strip(),
                                       ekleyen=ekleyen))
                    say["ifade_eklenen"] += 1
        s.commit()
    return say


def kufur_dosyasini_aktar(oturum_fabrikasi, yol: str) -> int:
    """Eski KUFUR_LISTESI dosyasındaki kelimeleri KÜFÜR türünün "aranacaklar" listesine ekler (K-035: sözlük artık
    kelime listesi). Listede olan tekrar eklenmez; arayüzden silinen kelime dosyada durdukça her açılışta geri gelir,
    bu yüzden aktarımdan sonra dosyanın silinmesi önerilir (log uyarır). Döner: eklenen sayısı."""
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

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

