"""Ses okuma (kanalları koruyarak), kanal ayrımı ve basit enerji tabanlı konuşma bölütleme (VAD).

Okuma kaynağı: Tugbacevikk/vietnamese-speech-to-text-models src/viet_asr/infrastructure/audio.py
(oradaki sürüm stereo'yu tek kanala indiriyordu; burada kanallar AYRI tutulur: santral kayıtlarında
genelde bir kanal müşteri, diğeri temsilcidir — konuşmacı ayrımı modeline gerek kalmaz).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

import numpy as np
import soundfile as sf

SR = 16000


class SesHatasi(Exception):
    pass


def _ffmpeg_kanal(yol: str) -> int:
    probe = shutil.which("ffprobe")
    if not probe:
        return 1
    try:
        cikti = subprocess.run([probe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                                "-of", "json", yol], capture_output=True, check=True, timeout=60).stdout
        return int(json.loads(cikti)["streams"][0]["channels"])
    except Exception:  # noqa: BLE001
        return 1


def _ffmpeg_oku(yol: str, max_sn: float | None = None) -> np.ndarray:
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise SesHatasi("bu biçim için ffmpeg gerekli (Windows: winget install Gyan.FFmpeg)")
    kanal = min(2, _ffmpeg_kanal(yol))
    try:
        # -t: başlığı yanıltıcı bir dosya bile en fazla max_sn saniyelik çıktı üretir (bellek sınırı); zaman aşımı 600 sn
        sinir = ["-t", f"{max_sn:.0f}"] if max_sn else []
        cikti = subprocess.run([exe, "-nostdin", "-v", "error", "-threads", "1", "-i", yol, *sinir, "-f", "f32le",
                                "-ac", str(kanal), "-ar", str(SR), "-"], capture_output=True, check=True,
                               timeout=600).stdout
    except subprocess.CalledProcessError as e:
        raise SesHatasi(f"ffmpeg sesi çözemedi: {e.stderr.decode(errors='ignore')[:200]}") from e
    except subprocess.TimeoutExpired:
        raise SesHatasi("ffmpeg sesi 10 dakikada çözemedi") from None
    ses = np.frombuffer(cikti, dtype=np.float32)
    if ses.size == 0:
        raise SesHatasi("ses boş")
    return ses.reshape(-1, kanal).T.copy()


def oku(yol: str, max_sn: float | None = None) -> np.ndarray:
    """→ (kanal, örnek) float32, 16 kHz. En fazla 2 kanal; max_sn verilirse en fazla o kadar saniye okunur."""
    try:
        bilgi = sf.info(yol)
        kare = int(max_sn * bilgi.samplerate) if max_sn else -1
        ses, sr = sf.read(yol, frames=kare, dtype="float32", always_2d=True)
    except Exception:  # noqa: BLE001 — soundfile açamadı (m4a, amr...): ffmpeg
        return _ffmpeg_oku(yol, max_sn)
    ses = ses[:, :2].T
    if sr != SR:
        import soxr

        ses = np.stack([soxr.resample(k, sr, SR).astype(np.float32) for k in ses])
    if ses.shape[1] == 0:
        raise SesHatasi("ses boş")
    return np.ascontiguousarray(ses)


def gercek_stereo_mu(ses: np.ndarray, esik: float = 0.98) -> bool:
    """İki kanal birbirinin kopyasıysa (mono kaydın stereo kaydedilmesi) ayrı konuşmacı sayılmaz."""
    if ses.shape[0] < 2:
        return False
    a, b = ses[0], ses[1]
    if np.allclose(a, b, atol=1e-4):
        return False
    sa, sb = a.std(), b.std()
    if sa < 1e-6 or sb < 1e-6:
        return True  # bir kanal sessiz: yine de ayrı kanal (ör. tek taraflı kayıt)
    return float(np.corrcoef(a, b)[0, 1]) < esik


@dataclass
class Bolut:
    bas: float  # sn
    bit: float

    def ornekler(self, kanal: np.ndarray) -> np.ndarray:
        return kanal[int(self.bas * SR): int(self.bit * SR)]


def bolutle(kanal: np.ndarray, cerceve_ms: int = 30, esik_db: float = 12.0, taban_db: float = -50.0,
            birlesme_sn: float = 0.6, min_sn: float = 0.3, pay_sn: float = 0.15, max_sn: float = 25.0) -> list[Bolut]:
    """Enerji tabanlı konuşma bölütleme. Gürültü tabanının esik_db üstündeki çerçeveler konuşma sayılır;
    birlesme_sn'den kısa sessizlikler birleştirilir; max_sn'den uzun bölütler en sessiz yerden bölünür.
    (Silero VAD'a göre kaba ama bağımlılıksız; telefon kaydında konuşma/sessizlik ayrımı genelde nettir.)"""
    n = int(SR * cerceve_ms / 1000)
    if kanal.size < n:
        return []
    cerceve = kanal[: kanal.size // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((cerceve.astype(np.float64) ** 2).mean(axis=1)) + 1e-10)
    taban = max(np.percentile(db, 20), -90.0)
    konusma = db > max(taban + esik_db, taban_db)

    adim = cerceve_ms / 1000
    bolutler: list[list[float]] = []
    for i in np.flatnonzero(konusma):
        t = i * adim
        if bolutler and t - bolutler[-1][1] <= birlesme_sn:
            bolutler[-1][1] = t + adim
        else:
            bolutler.append([t, t + adim])
    sure = kanal.size / SR
    sonuc: list[Bolut] = []
    for b, s in bolutler:
        if s - b < min_sn:
            continue
        b, s = max(0.0, b - pay_sn), min(sure, s + pay_sn)
        while s - b > max_sn:  # uzun bölütü en sessiz çerçeveden böl
            ara = db[int((b + max_sn / 2) / adim): int((b + max_sn) / adim)]
            kes = b + max_sn / 2 + int(np.argmin(ara)) * adim if ara.size else b + max_sn
            sonuc.append(Bolut(round(b, 3), round(kes, 3)))
            b = kes
        sonuc.append(Bolut(round(b, 3), round(s, 3)))
    return sonuc
