"""Yüklenen ses dosyasının gerçekten ses olduğunu ve sınırlar içinde kaldığını yükleme anında doğrular.

Uzantı tek başına güvence değildir (".wav" adlı her dosya WAV değildir). Üç kontrol yapılır:
1. Dosya imzası: ilk baytlar uzantının biçimine uymalı (RIFF/WAVE, fLaC, OggS, ID3/MPEG, ftyp, #!AMR, EBML, ASF).
2. İçerik: soundfile (wav/flac/ogg) ya da ffprobe ile okunur; en az bir ses akışı olmalı.
3. Sınırlar: süre (MAX_SURE_DK), kanal sayısı (1–8), örnekleme hızı (8–192 kHz).
Reddedilen dosya hiç kuyruğa girmez. Ses çözme (ses.py) ayrıca süre (-t) ve zaman aşımı sınırıyla çalışır.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

import soundfile as sf

EN_AZ_SR, EN_COK_SR, EN_COK_KANAL = 8000, 192000, 8
ASF = bytes.fromhex("3026B2758E66CF11A6D900AA0062CE6C")


class DosyaHatasi(Exception):
    """durum: HTTP kodu (415 biçim, 413 çok uzun, 422 bozuk/sınır dışı)."""

    def __init__(self, durum: int, mesaj: str):
        super().__init__(mesaj)
        self.durum = durum


def _mpeg(b: bytes) -> bool:  # ID3 etiketi ya da MPEG/ADTS çerçeve başı (11 bit 1)
    return b[:3] == b"ID3" or (len(b) > 1 and b[0] == 0xFF and (b[1] & 0xE0) == 0xE0)


def _ftyp(b: bytes) -> bool:  # MP4 ailesi (m4a, mp4, 3gp)
    return b[4:8] == b"ftyp"


IMZA = {
    ".wav": lambda b: b[:4] in (b"RIFF", b"RF64", b"BW64") and b[8:12] == b"WAVE",
    ".flac": lambda b: b[:4] == b"fLaC" or (b[:3] == b"ID3" and b"fLaC" in b),
    ".ogg": lambda b: b[:4] == b"OggS",
    ".opus": lambda b: b[:4] == b"OggS",
    ".mp3": _mpeg,
    ".aac": lambda b: _mpeg(b) or b[:4] == b"ADIF",
    ".m4a": _ftyp,
    ".mp4": _ftyp,
    ".3gp": _ftyp,
    ".amr": lambda b: b[:5] == b"#!AMR",
    ".webm": lambda b: b[:4] == b"\x1aE\xdf\xa3",
    ".wma": lambda b: b[:16] == ASF,
}


@dataclass
class SesBilgisi:
    sure: float | None  # None: biçim süreyi bildirmiyor (çözme aşaması yine -t ile sınırlı)
    kanal: int
    sr: int


def imza_uygun(bas: bytes, uz: str) -> bool:
    kontrol = IMZA.get(uz)
    return bool(kontrol and kontrol(bas))


def _ffprobe(yol: str) -> SesBilgisi | None:
    probe = shutil.which("ffprobe")
    if probe is None:
        return None  # ffprobe yok: imza kontrolüyle yetinilir; çözme aşaması zaten süre/zaman sınırlı
    try:
        cikti = subprocess.run(
            [probe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels,sample_rate:format=duration",
             "-of", "json", yol], capture_output=True, check=True, timeout=30).stdout
        veri = json.loads(cikti)
    except subprocess.TimeoutExpired:
        raise DosyaHatasi(422, "dosya incelenemedi (zaman aşımı)") from None
    except Exception:  # noqa: BLE001
        raise DosyaHatasi(422, "dosya çözülemedi: bozuk ya da ses değil") from None
    akis = (veri.get("streams") or [None])[0]
    if not akis:
        raise DosyaHatasi(422, "dosyada ses akışı yok")
    try:
        sure = float((veri.get("format") or {}).get("duration") or 0) or None  # bazı ham biçimlerde süre yazmaz
        return SesBilgisi(sure, int(akis.get("channels") or 0), int(akis.get("sample_rate") or 0))
    except (TypeError, ValueError):
        raise DosyaHatasi(422, "ses bilgisi okunamadı") from None


def dogrula(yol: str, uz: str, max_sn: float) -> SesBilgisi | None:
    """Uygun değilse DosyaHatasi. ffprobe yoksa ve soundfile açamıyorsa None (imza geçti, içerik denetlenemedi)."""
    with open(yol, "rb") as f:
        bas = f.read(64)
    if not imza_uygun(bas, uz):
        raise DosyaHatasi(415, f"dosya içeriği {uz} biçimine uymuyor")
    try:
        i = sf.info(yol)
        bilgi = SesBilgisi(i.frames / i.samplerate if i.samplerate else 0.0, i.channels, i.samplerate)
    except Exception:  # noqa: BLE001 — soundfile'ın açmadığı biçim (mp3, m4a, amr...)
        bilgi = _ffprobe(yol)
    if bilgi is None:
        if shutil.which("ffmpeg") is None:  # soundfile açamadı, ffmpeg de yok: bu dosya hiçbir yoldan çözülemez
            raise DosyaHatasi(415, f"bu {uz} dosyası çözülemiyor (bozuk ya da sunucuda ffmpeg kurulu değil)")
        return None
    if not EN_AZ_SR <= bilgi.sr <= EN_COK_SR:
        raise DosyaHatasi(422, f"örnekleme hızı desteklenmiyor: {bilgi.sr} Hz ({EN_AZ_SR}–{EN_COK_SR})")
    if not 1 <= bilgi.kanal <= EN_COK_KANAL:
        raise DosyaHatasi(422, f"kanal sayısı desteklenmiyor: {bilgi.kanal} (1–{EN_COK_KANAL})")
    if bilgi.sure is not None and bilgi.sure <= 0:
        raise DosyaHatasi(422, "ses süresi sıfır")
    if bilgi.sure is not None and bilgi.sure > max_sn:
        raise DosyaHatasi(413, f"ses {bilgi.sure / 60:.0f} dakika; en fazla {max_sn / 60:.0f} dakika")
    return bilgi
