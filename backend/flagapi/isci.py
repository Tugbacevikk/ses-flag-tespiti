"""Redis modunda worker süreci: kuyruktan iş alır ve analiz eder.

    $env:REDIS_URL="redis://localhost:6379/0"
    python -m flagapi.isci            (backend klasöründen)

Aynı makinede ya da başka makinelerde istenildiği kadar çalıştırılabilir; işler tüketici grubunda paylaşılır.
Kapasite: her worker STT_IS_PARCACIGI çekirdek kullanır (ör. 16 çekirdek, 2'şer → 8 worker).
"""
from __future__ import annotations

import logging
import signal

import redis

from .ayarlar import Ayarlar
from .db import baglan
from .flag import flag_motoru_kur
from .isleme import Isleyici
from .kuyruk import RedisTuketici
from .stt import stt_kur


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    a = Ayarlar()
    if not a.redis_url:
        raise SystemExit("REDIS_URL tanımlı değil. Redis'siz modda worker gerekmez: API işleri kendisi yapar.")
    _, Oturum = baglan(a.db_url)
    isleyici = Isleyici(a, Oturum, stt_kur(a.stt, a.mihu_dir, a.stt_is_parcacigi, a.whisper_model, a.whisper_cihaz,
                                                        a.whisper_is_parcacigi, a.whisper_isin, a.whisper_ipucu),
                        flag_motoru_kur(a.flag_model_dir, a.flag_onnx))
    tuketici = RedisTuketici(redis.Redis.from_url(a.redis_url), isleyici.isle, isleyici.birak, a.max_deneme)
    signal.signal(signal.SIGINT, lambda *_: tuketici.durdur())
    signal.signal(signal.SIGTERM, lambda *_: tuketici.durdur())
    tuketici.surekli()


if __name__ == "__main__":
    main()
