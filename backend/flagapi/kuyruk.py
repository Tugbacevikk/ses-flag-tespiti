"""İş kuyruğu: Redis Streams (üretim) ya da aynı süreçte iş parçacıkları (geliştirme).

Kaynak: Tugbacevikk/vietnamese-speech-to-text-models
        src/viet_asr/infrastructure/redis_streams.py ve thread_queue.py (ADR-0001: Celery yerine Redis Streams,
        Windows'ta da çalışır). Tek kuyruğa ("flag") indirildi; dil tespiti kuyruğu yok.

Redis deseni:
  - worker'lar bir tüketici grubunda mesaj paylaşır (XREADGROUP)
  - iş bitince XACK; süreç ölürse mesaj bekleyen listesinde kalır, claim_idle sonra başka worker XAUTOCLAIM ile alır
  - uzun işte heartbeat mesajı canlı tutar (XCLAIM min_idle=0)
  - hata: deneme hakkı varsa yeniden kuyruğa; yoksa iş "hata" olur ve mesaj ölü mektup akışına (DLQ) yazılır
"""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

AKIS = "flag:isler"
GRUP = "flag-isciler"
DLQ = "flag:dlq"


def _s(v) -> str:
    return v.decode() if isinstance(v, bytes) else str(v)


# ---------------------------------------------------------------- yerel mod

class ThreadKuyruk:
    """Aynı süreçte iş parçacığı havuzu. Süreç kapanırsa işler kaybolmaz: veritabanında 'sirada' kalırlar,
    API açılışta onları yeniden kuyruğa alır."""

    def __init__(self, isci: int, max_deneme: int = 3):
        self._havuz = ThreadPoolExecutor(isci, thread_name_prefix="flag-isci")
        self.max_deneme = max_deneme
        self._isle: Callable[[str], object] | None = None
        self._birak: Callable[[str, str], None] = lambda is_id, hata: None
        self._kilit = threading.Lock()
        self.bekleyen = 0
        self.islenen = 0

    def bagla(self, isle: Callable[[str], object], birak: Callable[[str, str], None]) -> None:
        self._isle, self._birak = isle, birak

    def _calistir(self, is_id: str) -> None:
        with self._kilit:
            self.bekleyen -= 1
            self.islenen += 1
        hata = ""
        try:
            for deneme in range(1, self.max_deneme + 1):
                try:
                    self._isle(is_id)
                    return
                except Exception as e:  # noqa: BLE001 — havuz ölmesin
                    log.exception("iş hata verdi %s (deneme %d/%d)", is_id, deneme, self.max_deneme)
                    hata = f"{type(e).__name__}: {e}"
            self._birak(is_id, f"en fazla deneme ({self.max_deneme}) aşıldı; son hata: {hata}")
        finally:
            with self._kilit:
                self.islenen -= 1

    def ekle(self, is_id: str) -> None:
        with self._kilit:
            self.bekleyen += 1
        self._havuz.submit(self._calistir, is_id)

    def durum(self) -> dict:
        return {"tur": "thread", "bekleyen": self.bekleyen, "islenmekte": self.islenen}

    def kapat(self, bekle: bool = True) -> None:
        self._havuz.shutdown(wait=bekle, cancel_futures=not bekle)


# ---------------------------------------------------------------- Redis Streams

class RedisKuyruk:
    """API tarafı: işi akışa ekler. İşleme ayrı süreçteki RedisTuketici'de (python -m flagapi.isci)."""

    def __init__(self, istemci, maxlen: int = 100_000):
        self.r, self.maxlen = istemci, maxlen

    def ekle(self, is_id: str, deneme: int = 1) -> None:
        self.r.xadd(AKIS, {"is_id": is_id, "deneme": str(deneme)}, maxlen=self.maxlen, approximate=True)

    def durum(self) -> dict:
        try:
            g = {_s(x["name"]): x for x in self.r.xinfo_groups(AKIS)}.get(GRUP)
            return {"tur": "redis", "bekleyen": int(g.get("lag") or 0) if g else int(self.r.xlen(AKIS)),
                    "islenmekte": int(g["pending"]) if g else 0,
                    "dlq": int(self.r.xlen(DLQ)) if self.r.exists(DLQ) else 0}
        except Exception:  # noqa: BLE001 — akış henüz yok
            return {"tur": "redis", "bekleyen": 0, "islenmekte": 0, "dlq": 0}

    def kapat(self, bekle: bool = True) -> None:
        pass


class RedisTuketici:
    def __init__(self, istemci, isle: Callable[[str], object], birak: Callable[[str, str], None],
                 max_deneme: int = 3, claim_idle_ms: int = 120_000, heartbeat_sn: float = 30.0,
                 block_ms: int = 2000, tuketici: str | None = None):
        self.r, self.isle, self.birak = istemci, isle, birak
        self.max_deneme, self.claim_idle_ms = max_deneme, claim_idle_ms
        self.heartbeat_sn, self.block_ms = heartbeat_sn, block_ms
        self.tuketici = tuketici or f"{socket.gethostname()}-{os.getpid()}"
        self._dur = threading.Event()

    def grubu_kur(self) -> None:
        try:
            self.r.xgroup_create(AKIS, GRUP, id="0", mkstream=True)
        except Exception as e:  # noqa: BLE001
            if "BUSYGROUP" not in str(e):
                raise

    def durdur(self) -> None:
        self._dur.set()

    def _sahipsizler(self) -> list[tuple[str, dict]]:
        try:
            res = self.r.xautoclaim(AKIS, GRUP, self.tuketici, self.claim_idle_ms, start_id="0-0", count=1)
        except Exception:  # noqa: BLE001 — eski Redis (< 6.2) XAUTOCLAIM bilmez
            return []
        msgs = res[1] if res and len(res) > 1 else []
        return [(m[0], m[1]) for m in msgs if m and m[1]]

    def _yeniler(self) -> list[tuple[str, dict]]:
        res = self.r.xreadgroup(GRUP, self.tuketici, {AKIS: ">"}, count=1, block=self.block_ms)
        return [(m[0], m[1]) for _, msgs in (res or []) for m in msgs]

    def _teslim_sayisi(self, msg_id) -> int:
        p = self.r.xpending_range(AKIS, GRUP, min=msg_id, max=msg_id, count=1)
        return int(p[0]["times_delivered"]) if p else 1

    def _kalp(self, msg_id, bitti: threading.Event) -> None:
        while not bitti.wait(self.heartbeat_sn):
            try:
                self.r.xclaim(AKIS, GRUP, self.tuketici, 0, [msg_id], justid=True)
            except Exception:  # noqa: BLE001
                log.warning("heartbeat başarısız: %s", msg_id)

    def isle_mesaj(self, msg_id, alanlar: dict) -> None:
        is_id = _s(alanlar.get("is_id") or alanlar.get(b"is_id"))
        deneme = int(_s(alanlar.get("deneme") or alanlar.get(b"deneme") or "1"))
        toplam = deneme + self._teslim_sayisi(msg_id) - 1
        if toplam > self.max_deneme:
            self._vazgec(msg_id, is_id, f"en fazla deneme ({self.max_deneme}) aşıldı")
            return
        bitti = threading.Event()
        kalp = threading.Thread(target=self._kalp, args=(msg_id, bitti), daemon=True)
        kalp.start()
        try:
            self.isle(is_id)
        except Exception as e:  # noqa: BLE001
            log.exception("iş hata verdi %s deneme=%d", is_id, toplam)
            if toplam < self.max_deneme:
                self.r.xadd(AKIS, {"is_id": is_id, "deneme": str(toplam + 1)})
            else:
                self._vazgec(msg_id, is_id, f"{type(e).__name__}: {e}", onayla=False)
        finally:
            bitti.set()
            kalp.join(timeout=1)
        self.r.xack(AKIS, GRUP, msg_id)

    def _vazgec(self, msg_id, is_id: str, neden: str, onayla: bool = True) -> None:
        log.error("iş bırakıldı %s: %s", is_id, neden)
        self.r.xadd(DLQ, {"is_id": is_id, "neden": neden[:500], "zaman": str(int(time.time()))},
                    maxlen=100_000, approximate=True)
        self.birak(is_id, neden)
        if onayla:
            self.r.xack(AKIS, GRUP, msg_id)

    def bir_tur(self) -> int:
        msgs = self._sahipsizler() or self._yeniler()
        for msg_id, alanlar in msgs:
            self.isle_mesaj(msg_id, alanlar)
        return len(msgs)

    def surekli(self) -> None:
        self.grubu_kur()
        log.info("kuyruk dinleniyor: %s (tüketici %s)", AKIS, self.tuketici)
        while not self._dur.is_set():
            try:
                self.bir_tur()
            except Exception as e:  # noqa: BLE001
                if "Connection" not in type(e).__name__:
                    raise
                log.warning("Redis'e ulaşılamıyor, 5 sn sonra tekrar")
                self._dur.wait(5)
