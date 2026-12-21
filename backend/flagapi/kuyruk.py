"""İş kuyruğu: Redis Streams (üretim) ya da aynı süreçte iş parçacıkları (geliştirme).

Kaynak: Tugbacevikk/vietnamese-speech-to-text-models
        src/viet_asr/infrastructure/redis_streams.py ve thread_queue.py (ADR-0001: Celery yerine Redis Streams,
        Windows'ta da çalışır). Tek kuyruğa ("flag") indirildi; dil tespiti kuyruğu yok.

Redis deseni:
  - worker'lar bir tüketici grubunda mesaj paylaşır (XREADGROUP)
  - iş bitince XACK; süreç ölürse mesaj bekleyen listesinde kalır, claim_idle sonra başka worker XAUTOCLAIM ile alır
  - uzun işte heartbeat mesajı canlı tutar (XCLAIM min_idle=0)
  - hata: deneme hakkı varsa yeniden kuyruğa; yoksa iş "hata" olur ve mesaj ölü mektup akışına (DLQ) yazılır
  - öncelik: "yuksek" işler ayrı akışta (flag:isler:yuksek); işçi her turda önce oraya bakar
  - iki aşama (darboğaz olmasın diye): ağır aşama (ses → metin) "flag:isler*" akışlarında; hafif işler ayrı akışta
    ("flag:hafif"): kimliği "f:" ile başlayan = bir çağrının flag aşaması, "g:" ile başlayan = arka plan görevi
    (gorevler.py). İşçi hangi akışları dinleyeceğini seçer (isci.py --asama stt | hafif | hepsi): ses işçileri ve
    flag işçileri ayrı makinelerde, ayrı sayıda çalıştırılabilir; uzun bir ses kuyruğu flag işlerini bekletmez.
"""
from __future__ import annotations

import heapq
import itertools
import logging
import os
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

AKIS = "flag:isler"
AKIS_YUKSEK = "flag:isler:yuksek"
AKIS_HAFIF = "flag:hafif"
AKISLAR_STT = (AKIS_YUKSEK, AKIS)  # öncelik sırası
AKISLAR = (AKIS_HAFIF, AKIS_YUKSEK, AKIS)  # hepsi: hafif işler kısa sürer, önce onlar
ASAMA_AKISLARI = {"hepsi": AKISLAR, "stt": AKISLAR_STT, "hafif": (AKIS_HAFIF,)}
HAFIF_ONEK = ("f:", "g:")
GRUP = "flag-isciler"
DLQ = "flag:dlq"
CANLI = "flag:isci:"  # + tüketici adı; işçi her turda yeniler (TTL), sağlık/metrics canlı işçileri sayar
CANLI_TTL_SN = 60
ONCELIK = {"yuksek": 0, "normal": 1}
EN_COK_BEKLEME_SN = 60.0


def yeniden_bekleme(deneme: int, taban_sn: float) -> float:
    """Başarısız denemeden sonra bekleme: taban, 2×taban, 4×taban… (en fazla 60 sn). Geçici hatalar (veritabanı
    kilidi, bellek sıkışması, ağ) kendiliğinden düzelsin diye; hemen yeniden denemek çoğu zaman aynı hatayı verir."""
    return 0.0 if taban_sn <= 0 else min(EN_COK_BEKLEME_SN, taban_sn * 2 ** (deneme - 1))


def _s(v) -> str:
    return v.decode() if isinstance(v, bytes) else str(v)


def hafif_mi(kimlik: str) -> bool:
    """Flag aşaması ("f:<iş>") ya da arka plan görevi ("g:<görev>"): ses modeli gerektirmez."""
    return kimlik.startswith(HAFIF_ONEK)


# ---------------------------------------------------------------- yerel mod

class ThreadKuyruk:
    """Aynı süreçte iş parçacığı havuzu. Süreç kapanırsa işler kaybolmaz: veritabanında 'sirada' kalırlar,
    API açılışta onları yeniden kuyruğa alır."""

    def __init__(self, isci: int, max_deneme: int = 3, bekleme_sn: float = 0.0):
        self.bekleme_sn = bekleme_sn
        self._havuz = ThreadPoolExecutor(isci, thread_name_prefix="flag-isci")
        self.max_deneme = max_deneme
        self._isle: Callable[[str], object] | None = None
        self._birak: Callable[[str, str], None] = lambda is_id, hata: None
        self._kilit = threading.Lock()
        self._sira: list[tuple[int, int, str]] = []  # (öncelik, geliş no, iş) — havuz her işte en önceliklisini alır
        self._no = itertools.count()
        self.bekleyen = 0
        self.islenen = 0

    def bagla(self, isle: Callable[[str], object], birak: Callable[[str, str], None]) -> None:
        self._isle, self._birak = isle, birak

    def _calistir(self) -> None:
        with self._kilit:
            _, _, is_id = heapq.heappop(self._sira)  # o an bekleyenlerin en öncelikli/eskisi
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
                    if deneme < self.max_deneme:
                        time.sleep(yeniden_bekleme(deneme, self.bekleme_sn))
            self._birak(is_id, f"en fazla deneme ({self.max_deneme}) aşıldı; son hata: {hata}")
        finally:
            with self._kilit:
                self.islenen -= 1

    def ekle(self, is_id: str, oncelik: str = "normal") -> None:
        with self._kilit:  # hafif işler (flag aşaması, görev) kısa sürer: sesten önce
            heapq.heappush(self._sira, (-1 if hafif_mi(is_id) else ONCELIK.get(oncelik, 1), next(self._no), is_id))
            self.bekleyen += 1
        self._havuz.submit(self._calistir)

    def durum(self) -> dict:
        return {"tur": "thread", "bekleyen": self.bekleyen, "islenmekte": self.islenen,
                "isci": self._havuz._max_workers}

    def kapat(self, bekle: bool = True) -> None:
        self._havuz.shutdown(wait=bekle, cancel_futures=not bekle)


# ---------------------------------------------------------------- Redis Streams

class RedisKuyruk:
    """API tarafı: işi akışa ekler. İşleme ayrı süreçteki RedisTuketici'de (python -m flagapi.isci)."""

    def __init__(self, istemci, maxlen: int = 100_000):
        self.r, self.maxlen = istemci, maxlen

    def ekle(self, is_id: str, oncelik: str = "normal", deneme: int = 1) -> None:
        akis = AKIS_HAFIF if hafif_mi(is_id) else AKIS_YUKSEK if oncelik == "yuksek" else AKIS
        self.r.xadd(akis, {"is_id": is_id, "deneme": str(deneme)}, maxlen=self.maxlen, approximate=True)

    def durum(self) -> dict:
        bekleyen = islenmekte = hafif = 0
        for akis in AKISLAR:
            try:
                if not self.r.exists(akis):
                    continue
                g = {_s(x["name"]): x for x in self.r.xinfo_groups(akis)}.get(GRUP)
                n = int(g.get("lag") or 0) if g else int(self.r.xlen(akis))
                bekleyen += n
                hafif += n if akis == AKIS_HAFIF else 0
                islenmekte += int(g["pending"]) if g else 0
            except Exception:  # noqa: BLE001 — akış henüz yok
                continue
        return {"tur": "redis", "bekleyen": bekleyen, "hafif_bekleyen": hafif, "islenmekte": islenmekte,
                "dlq": int(self.r.xlen(DLQ)) if self.r.exists(DLQ) else 0, "isci": len(self.canli_isciler())}

    def canli_isciler(self) -> list[str]:
        try:
            return sorted(_s(k).removeprefix(CANLI) for k in self.r.scan_iter(f"{CANLI}*"))
        except Exception:  # noqa: BLE001
            return []

    def kapat(self, bekle: bool = True) -> None:
        pass


class RedisTuketici:
    def __init__(self, istemci, isle: Callable[[str], object], birak: Callable[[str, str], None],
                 max_deneme: int = 3, claim_idle_ms: int = 120_000, heartbeat_sn: float = 30.0,
                 block_ms: int = 2000, tuketici: str | None = None, akislar: tuple[str, ...] = AKISLAR,
                 bekleme_sn: float = 0.0):
        self.r, self.isle, self.birak = istemci, isle, birak
        self.bekleme_sn = bekleme_sn
        self.akislar = tuple(akislar)  # öncelik sırasıyla dinlenen akışlar (isci.py --asama)
        self.max_deneme, self.claim_idle_ms = max_deneme, claim_idle_ms
        self.heartbeat_sn, self.block_ms = heartbeat_sn, block_ms
        self.tuketici = tuketici or f"{socket.gethostname()}-{os.getpid()}"
        self._dur = threading.Event()

    def grubu_kur(self) -> None:
        for akis in self.akislar:
            try:
                self.r.xgroup_create(akis, GRUP, id="0", mkstream=True)
            except Exception as e:  # noqa: BLE001
                if "BUSYGROUP" not in str(e):
                    raise

    def durdur(self) -> None:
        self._dur.set()

    def _sahipsizler(self) -> list[tuple[str, str, dict]]:
        for akis in self.akislar:
            try:
                res = self.r.xautoclaim(akis, GRUP, self.tuketici, self.claim_idle_ms, start_id="0-0", count=1)
            except Exception:  # noqa: BLE001 — eski Redis (< 6.2) XAUTOCLAIM bilmez
                return []
            msgs = [(akis, m[0], m[1]) for m in (res[1] if res and len(res) > 1 else []) if m and m[1]]
            if msgs:
                return msgs
        return []

    def _yeniler(self) -> list[tuple[str, str, dict]]:
        # öncelik sırasıyla beklemeden bak; hiçbirinde yoksa hepsini birden bekle ve yine öncelikliden başla
        res = None
        for akis in self.akislar[:-1]:
            res = self.r.xreadgroup(GRUP, self.tuketici, {akis: ">"}, count=1)
            if res:
                break
        if not res:
            res = self.r.xreadgroup(GRUP, self.tuketici, {a: ">" for a in self.akislar}, count=1, block=self.block_ms)
        msgs = [(_s(akis), m[0], m[1]) for akis, ms in (res or []) for m in ms]
        msgs.sort(key=lambda x: self.akislar.index(x[0]))
        return msgs  # okunan her mesaj işlenir (okunup bırakılan mesaj claim süresince bekler)

    def _teslim_sayisi(self, akis: str, msg_id) -> int:
        p = self.r.xpending_range(akis, GRUP, min=msg_id, max=msg_id, count=1)
        return int(p[0]["times_delivered"]) if p else 1

    def _kalp(self, akis: str, msg_id, bitti: threading.Event) -> None:
        while not bitti.wait(self.heartbeat_sn):
            try:
                self.r.xclaim(akis, GRUP, self.tuketici, 0, [msg_id], justid=True)
            except Exception:  # noqa: BLE001
                log.warning("heartbeat başarısız: %s", msg_id)

    def isle_mesaj(self, msg_id, alanlar: dict, akis: str = AKIS) -> None:
        is_id = _s(alanlar.get("is_id") or alanlar.get(b"is_id"))
        deneme = int(_s(alanlar.get("deneme") or alanlar.get(b"deneme") or "1"))
        toplam = deneme + self._teslim_sayisi(akis, msg_id) - 1
        if toplam > self.max_deneme:
            self._vazgec(akis, msg_id, is_id, f"en fazla deneme ({self.max_deneme}) aşıldı")
            return
        bitti = threading.Event()
        kalp = threading.Thread(target=self._kalp, args=(akis, msg_id, bitti), daemon=True)
        kalp.start()
        try:
            self.isle(is_id)
        except Exception as e:  # noqa: BLE001
            log.exception("iş hata verdi %s deneme=%d", is_id, toplam)
            if toplam < self.max_deneme:
                # kalp atışı sürerken bekle (mesaj başka işçiye geçmesin), sonra yeniden kuyruğa
                self._dur.wait(yeniden_bekleme(toplam, self.bekleme_sn))
                self.r.xadd(akis, {"is_id": is_id, "deneme": str(toplam + 1)})
            else:
                self._vazgec(akis, msg_id, is_id, f"{type(e).__name__}: {e}", onayla=False)
        finally:
            bitti.set()
            kalp.join(timeout=1)
        self.r.xack(akis, GRUP, msg_id)

    def _vazgec(self, akis: str, msg_id, is_id: str, neden: str, onayla: bool = True) -> None:
        log.error("iş bırakıldı %s: %s", is_id, neden)
        self.r.xadd(DLQ, {"is_id": is_id, "neden": neden[:500], "zaman": str(int(time.time()))},
                    maxlen=100_000, approximate=True)
        self.birak(is_id, neden)
        if onayla:
            self.r.xack(akis, GRUP, msg_id)

    def canli_bildir(self) -> None:
        try:
            self.r.set(CANLI + self.tuketici, str(int(time.time())), ex=CANLI_TTL_SN)
        except Exception:  # noqa: BLE001 — Redis kısa süre yoksa döngü zaten bekler
            pass

    def bir_tur(self) -> int:
        self.canli_bildir()
        msgs = self._sahipsizler() or self._yeniler()
        for akis, msg_id, alanlar in msgs:
            self.isle_mesaj(msg_id, alanlar, akis)
        return len(msgs)

    def surekli(self) -> None:
        self.grubu_kur()
        log.info("kuyruk dinleniyor: %s (tüketici %s)", ", ".join(self.akislar), self.tuketici)
        while not self._dur.is_set():
            try:
                self.bir_tur()
            except Exception as e:  # noqa: BLE001
                if "Connection" not in type(e).__name__:
                    raise
                log.warning("Redis'e ulaşılamıyor, 5 sn sonra tekrar")
                self._dur.wait(5)
