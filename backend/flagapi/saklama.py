"""KVKK saklama süresi ve silme. Süresi dolan ses dosyaları silinir; metin süresi dolan çağrı tümüyle silinir
(sıralar, flag'ler, işler, incelemeler dahil). API süreci açılışta ve her TEMIZLIK_SAAT saatte bir çalıştırır."""
from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select

from .db import Cagri, Flag, Inceleme, Is, Sira

log = logging.getLogger(__name__)
TEMIZLIK_SAAT = 6


def _simdi() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)  # db.simdi ile aynı (saat dilimsiz UTC)


def cagri_sil(s, cagri: Cagri) -> None:
    """Çağrıyı ve ona bağlı her şeyi siler (KVKK silme talebi). Commit çağıran yapar."""
    Path(cagri.yol).unlink(missing_ok=True)
    for tablo in (Inceleme, Flag, Sira, Is):
        s.execute(delete(tablo).where(tablo.cagri_id == cagri.id))
    s.delete(cagri)


def temizle(a, Oturum, simdi: datetime | None = None) -> dict:
    from .canli_ayar import tazele

    tazele(a, Oturum)  # saklama süreleri Ayarlar sayfasından değişebilir
    simdi = simdi or _simdi()
    sonuc = {"ses_silinen": 0, "cagri_silinen": 0}
    with Oturum() as s:
        if a.metin_saklama_gun > 0:
            sinir = simdi - timedelta(days=a.metin_saklama_gun)
            for c in s.scalars(select(Cagri).where(Cagri.olusturma < sinir)):
                cagri_sil(s, c)
                sonuc["cagri_silinen"] += 1
        if not getattr(a, "ses_sakla", True):  # SES_SAKLA=hayir: önceden kalmış sesler de silinir (işi bitmiş olanlar)
            for c in s.scalars(select(Cagri).where(Cagri.durum.in_(("bitti", "hata")))):
                p = Path(c.yol)
                if p.exists():
                    p.unlink()
                    sonuc["ses_silinen"] += 1
        elif a.ses_saklama_gun > 0:
            sinir = simdi - timedelta(days=a.ses_saklama_gun)
            for c in s.scalars(select(Cagri).where(Cagri.olusturma < sinir)):
                p = Path(c.yol)
                if p.exists():
                    p.unlink()
                    sonuc["ses_silinen"] += 1
        s.commit()
    if any(sonuc.values()):
        log.info("saklama temizliği: %s", sonuc)
    return sonuc


def zamanlayici_baslat(a, Oturum) -> threading.Event:
    dur = threading.Event()

    def dongu():
        while not dur.is_set():
            try:
                temizle(a, Oturum)
            except Exception:  # noqa: BLE001 — temizlik hatası API'yi düşürmesin
                log.exception("saklama temizliği başarısız")
            dur.wait(TEMIZLIK_SAAT * 3600)

    threading.Thread(target=dongu, name="saklama", daemon=True).start()
    return dur
