"""Redis modunda işçi süreci: kuyruktan iş alır ve işler.

    $env:REDIS_URL="redis://localhost:6379/0"
    python -m flagapi.isci                  (backend klasöründen; ses + flag + görevler, tek süreç)
    python -m flagapi.isci --asama stt      yalnız ses → metin (ağır; ses modeli yüklenir, flag modeli yüklenmez)
    python -m flagapi.isci --asama hafif    yalnız flag aşaması + arka plan görevleri (ses modeli yüklenmez)

Aşamayı ISCI_ASAMA ortam değişkeni de seçer. Aynı makinede ya da başka makinelerde istenildiği kadar
çalıştırılabilir; işler tüketici grubunda paylaşılır. Ses işçisi sayısı ses yüküne (STT çekirdek/GPU), hafif işçi
sayısı flag + görev yüküne göre ayrı ayarlanır: uzun bir ses kuyruğu flag'lemeyi ve arayüz görevlerini bekletmez.
Kapasite: her ses işçisi STT_IS_PARCACIGI çekirdek kullanır (ör. 16 çekirdek, 2'şer → 8 ses işçisi).
"""
from __future__ import annotations

import argparse
import dataclasses
import logging
import os
import signal

import redis

from .ayarlar import Ayarlar
from .db import baglan
from .flag import BosFlagMotoru, flag_motoru_kur
from .gorevler import Gorevci
from .isleme import Isleyici
from .kuyruk import ASAMA_AKISLARI, RedisKuyruk, RedisTuketici
from .stt import SessizStt, stt_kur


def isleyici_kur(a: Ayarlar, Oturum, asama: str) -> Isleyici:
    """Aşamanın gerektirdiği modellerle işleyici: hafif işçi ses/konuşmacı modellerini, ses işçisi flag modelini
    yüklemez (bellek)."""
    if asama == "hafif":
        a = dataclasses.replace(a, diarizasyon_segment=None, diarizasyon_gomme=None, temsilci_sesleri=None,
                                rol_model_dir="-", konusmaci_metin_dir="-")
        stt = SessizStt()
    else:
        stt = stt_kur(a.stt, a.mihu_dir, a.stt_is_parcacigi, a.whisper_model, a.whisper_cihaz,
                      a.whisper_is_parcacigi, a.whisper_isin, a.whisper_ipucu)
    flag = BosFlagMotoru() if asama == "stt" else flag_motoru_kur(a.flag_model_dir, a.flag_onnx)
    return Isleyici(a, Oturum, stt, flag)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--asama", choices=sorted(ASAMA_AKISLARI), default=os.getenv("ISCI_ASAMA", "hepsi"))
    asama = ap.parse_args().asama
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    a = Ayarlar()
    if not a.redis_url:
        raise SystemExit("REDIS_URL tanımlı değil. Redis'siz modda işçi gerekmez: API işleri kendisi yapar.")
    _, Oturum = baglan(a.db_url)
    r = redis.Redis.from_url(a.redis_url)
    isleyici = isleyici_kur(a, Oturum, asama)
    if asama != "stt":  # flag aşamasını yapan işçide anlam modeli önceden yüklensin (ilk çağrı beklemesin)
        isleyici.anlam_isit()
    gorevci = Gorevci(isleyici, RedisKuyruk(r))
    tuketici = RedisTuketici(r, gorevci.isle, gorevci.birak, a.max_deneme, akislar=ASAMA_AKISLARI[asama],
                             bekleme_sn=a.yeniden_bekleme_sn)
    logging.getLogger(__name__).info("işçi aşaması: %s", asama)
    signal.signal(signal.SIGINT, lambda *_: tuketici.durdur())
    signal.signal(signal.SIGTERM, lambda *_: tuketici.durdur())
    tuketici.surekli()


if __name__ == "__main__":
    main()
