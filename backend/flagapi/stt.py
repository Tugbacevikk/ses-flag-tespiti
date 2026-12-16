"""Konuşma tanıma motorları. Arayüz: yaz(16 kHz float32 bölüt) → [Kelime] (bölütün başına göre zamanlı).

MihuStt kaynağı: Tugbacevikk/sesli-asistan-gateway src/sesli_asistan/stt/sherpa_engine.py (yükleme, baş/son
sessizlik) ve Tugbacevikk/vietnamese-speech-to-text-models sherpa_asr.py `_group_tokens` (parçaları kelimeye
birleştirme ve zaman verme). Model: mihuai/turkish-stt-66m-v2 — mihu Community License v1.0 ("Powered by mihu").
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

log = logging.getLogger(__name__)
SR = 16000
BAS_SESSIZLIK = 0.3   # akışlı model ilk kelimeyi düşürmesin (gateway santral denemesi, 02.11.2026)
SON_SESSIZLIK = 0.5   # kod çözücü son kelimeleri de versin
_AYIRICI = ("▁", " ")


@dataclass
class Kelime:
    metin: str
    bas: float
    bit: float
    olasilik: float | None = None  # STT'nin kelimeye güveni (Whisper word.probability); vermeyen motorda yok


class Stt(Protocol):
    ad: str

    def yaz(self, ornekler: np.ndarray) -> list[Kelime]: ...


def tr_kucuk(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


def parcalari_birlestir(parcalar: list[str], zamanlar: list[float], bitis: float,
                        max_kelime_sn: float = 1.0) -> list[Kelime]:
    """BPE parçaları ("▁iptal", "▁et", "mek") → kelimeler. Bitiş = sonraki kelimenin başı (en fazla max_kelime_sn)."""
    kelimeler: list[list] = []
    yeni = True
    for p, t in zip(parcalar, zamanlar):
        if p.strip(" ▁") == "":
            yeni = True
            continue
        if p.startswith(_AYIRICI) or yeni or not kelimeler:
            kelimeler.append([p.lstrip(" ▁"), float(t)])
            yeni = False
        else:
            kelimeler[-1][0] += p
    sonuc = []
    for i, (m, b) in enumerate(kelimeler):
        sonraki = kelimeler[i + 1][1] if i + 1 < len(kelimeler) else bitis
        m = "".join(ch for ch in tr_kucuk(m) if ch.isalnum() or ch in "'’")
        if m:
            sonuc.append(Kelime(m, round(b, 3), round(max(b, min(sonraki, b + max_kelime_sn)), 3)))
    return sonuc


class MihuStt:
    ad = "mihu-turkish-stt-66m-v2"

    def __init__(self, model_dir: str, is_parcacigi: int = 2, esz_cozum: int = 2, tanimlayici=None):
        self.rec = tanimlayici if tanimlayici is not None else self._yukle(Path(model_dir), is_parcacigi)
        self._yuva = threading.Semaphore(max(1, esz_cozum))

    @staticmethod
    def _yukle(d: Path, is_parcacigi: int):
        import sherpa_onnx

        dosyalar = {k: next(iter(sorted(d.glob(f"{k}*.onnx"))), None) for k in ("encoder", "decoder", "joiner")}
        eksik = [k for k, v in dosyalar.items() if v is None] + ([] if (d / "tokens.txt").exists() else ["tokens.txt"])
        if eksik:
            raise FileNotFoundError(f"{d}: {', '.join(eksik)} yok. Modeli indir: "
                                    "huggingface.co/mihuai/turkish-stt-66m-v2 (lisansı oku) → MIHU_DIR")
        log.info("mihu yükleniyor: %s (%d iş parçacığı)", d, is_parcacigi)
        ortak = dict(tokens=str(d / "tokens.txt"), encoder=str(dosyalar["encoder"]), decoder=str(dosyalar["decoder"]),
                     joiner=str(dosyalar["joiner"]), num_threads=is_parcacigi, sample_rate=SR, feature_dim=80,
                     decoding_method="modified_beam_search", max_active_paths=4)
        # Deneysel: STT_HOTWORDS dosyasındaki kelimelere (ör. küfürler) öncelik ver. Yanlış alarmı da artırabilir:
        # açmadan önce uctan_uca ile AÇIK/KAPALI karşılaştır. BPE sözlüğü (bpe.vocab) yoksa çalışmaz, yok sayılır.
        sicak = os.getenv("STT_HOTWORDS")
        if sicak:
            vocab = os.getenv("STT_BPE_VOCAB") or str(d / "bpe.vocab")
            try:
                if not Path(sicak).exists() or not Path(vocab).exists():
                    raise FileNotFoundError(f"{sicak} ya da {vocab} yok")
                rec = sherpa_onnx.OnlineRecognizer.from_transducer(
                    **ortak, hotwords_file=sicak, hotwords_score=float(os.getenv("STT_HOTWORDS_SKOR", "1.5")),
                    modeling_unit="bpe", bpe_vocab=vocab)
                log.info("STT öncelikli kelimeler açık: %s", sicak)
                return rec
            except Exception as e:  # noqa: BLE001
                log.warning("STT_HOTWORDS kullanılamadı (%s); normal çözümleme ile devam", e)
        return sherpa_onnx.OnlineRecognizer.from_transducer(**ortak)

    def yaz(self, ornekler: np.ndarray) -> list[Kelime]:
        if ornekler.size == 0:
            return []
        x = np.ascontiguousarray(ornekler, dtype=np.float32)
        with self._yuva:
            s = self.rec.create_stream()
            s.accept_waveform(SR, np.zeros(int(SR * BAS_SESSIZLIK), np.float32))
            s.accept_waveform(SR, x)
            s.accept_waveform(SR, np.zeros(int(SR * SON_SESSIZLIK), np.float32))
            s.input_finished()
            while self.rec.is_ready(s):
                self.rec.decode_stream(s)
            r = self.rec.get_result_all(s)
        sure = x.size / SR
        zamanlar = [max(0.0, t - BAS_SESSIZLIK) for t in r.timestamps]  # baştaki eklenen sessizliği düş
        return [Kelime(k.metin, min(k.bas, sure), min(k.bit, sure))
                for k in parcalari_birlestir(list(r.tokens), zamanlar, sure)]


ONISLEYICI_128 = {  # Whisper large-v3 / turbo ses özellikleri (128 mel); v1-v2/small/medium 80 mel
    "chunk_length": 30, "feature_extractor_type": "WhisperFeatureExtractor", "feature_size": 128,
    "hop_length": 160, "n_fft": 400, "n_samples": 480000, "nb_max_frames": 3000, "padding_side": "right",
    "padding_value": 0.0, "processor_class": "WhisperProcessor", "return_attention_mask": False,
    "sampling_rate": 16000}


def ct2_klasor_tamamla(klasor: Path) -> None:
    """Kendi ince ayarımızın CTranslate2 klasöründe preprocessor_config.json yoksa faster-whisper 80 mel varsayar ve
    large-v3 tabanlı modelde "expected (1, 128, 3000)" hatası verir. Eksikse 128 mel ayarını yazar."""
    import json

    yol = klasor / "preprocessor_config.json"
    if (klasor / "model.bin").exists() and not yol.exists():
        mel = 128
        hf = klasor.parent / klasor.name.removesuffix("-ct2") / "config.json"  # birleşik HF modeli yanındaysa
        if hf.exists():
            mel = json.loads(hf.read_text(encoding="utf-8")).get("num_mel_bins", 128)
        try:
            yol.write_text(json.dumps({**ONISLEYICI_128, "feature_size": mel}, indent=2), encoding="utf-8")
            log.info("preprocessor_config.json eklendi (%d mel): %s", mel, klasor)
        except OSError:  # salt okunur klasör (Docker'da /modeller :ro): bir kez yerelde çalıştırıp dosyayı yaz
            log.error("preprocessor_config.json yazılamadı (salt okunur?): %s — model 80 mel sanabilir", klasor)


def cuda_dll_yukle() -> None:
    """Windows: CTranslate2 cuBLAS/cuDNN DLL'lerini kendisi bulamıyor ("cublas64_12.dll is not found").
    PyTorch'un CUDA paketi aynı DLL'leri taşır; torch'u içe aktarmak onları sürece yükler."""
    try:
        import torch

        if torch.cuda.is_available():
            torch.zeros(1, device="cuda")
    except Exception:  # noqa: BLE001
        pass


class WhisperStt:
    """faster-whisper (CTranslate2). Model: hazır ad ("large-v3-turbo") ya da kendi ince ayarımız
    (src/whisper_egit.py --ct2 → modeller/whisper-tel-ct2). Whisper MIT lisanslı.
    Kelime zamanları word_timestamps ile; çıktı mihu ile aynı biçime (küçük harf, noktalamasız) getirilir,
    böylece flag modeli ve konuşmacı ayırma değişmeden çalışır."""

    EN_KISA_SN = 0.25  # çok kısa bölütte Whisper uydurur ("Altyazı M.K." gibi)

    def __init__(self, model: str, cihaz: str = "auto", is_parcacigi: int = 0, esz_cozum: int = 1, tanimlayici=None,
                 isin: int = 5, ipucu: str | None = None):
        """is_parcacigi 0: bütün çekirdekler. isin (beam): 5 en doğru; işlemcide 1–2 belirgin hızlı.
        ipucu: alan kelimeleri ("fatura, taahhüt, iptal, iade…"); her 30 sn pencereye ipucu olarak verilir
        (faster-whisper hotwords). Yanlış duyulan alan kelimelerini düzeltebilir; uydurmayı da artırabilir: ölçmeden açma."""
        self.ad = "whisper:" + Path(model).name
        self.isin = max(1, isin)
        self.ipucu = ipucu or None
        self.model = tanimlayici if tanimlayici is not None else self._yukle(model, cihaz, is_parcacigi)
        self._yuva = threading.Semaphore(max(1, esz_cozum))

    @staticmethod
    def _yukle(model: str, cihaz: str, is_parcacigi: int):
        from faster_whisper import WhisperModel

        if Path(model).is_dir():
            ct2_klasor_tamamla(Path(model))
        if cihaz == "auto":
            try:
                import ctranslate2

                cihaz = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            except Exception:  # noqa: BLE001
                cihaz = "cpu"
        if cihaz == "cuda":
            cuda_dll_yukle()
        tur = "int8_float16" if cihaz == "cuda" else "int8"
        log.info("whisper yükleniyor: %s (%s, %s)", model, cihaz, tur)
        return WhisperModel(model, device=cihaz, compute_type=tur, cpu_threads=is_parcacigi or (os.cpu_count() or 4))

    @staticmethod
    def _supheli(seg) -> bool:
        """Sessizlik/gürültüde uydurulmuş bölüt: konuşma yok olasılığı yüksek ve emin değil, ya da kendini tekrar."""
        return (getattr(seg, "no_speech_prob", 0) > 0.6 and getattr(seg, "avg_logprob", 0) < -1.0) \
            or getattr(seg, "compression_ratio", 0) > 2.4

    def _coz(self, x: np.ndarray, vad: bool) -> list[Kelime]:
        x = np.ascontiguousarray(x, dtype=np.float32)
        sure = x.size / SR
        with self._yuva:
            ek = {"hotwords": self.ipucu} if self.ipucu else {}
            bolutler, _ = self.model.transcribe(x, language="tr", beam_size=self.isin, word_timestamps=True,
                                                condition_on_previous_text=False, vad_filter=vad, **ek)
            bolutler = list(bolutler)
        sonuc = []
        for seg in bolutler:
            if self._supheli(seg):
                continue
            for w in seg.words or []:
                for parca in tr_kucuk(w.word).split():
                    m = "".join(ch for ch in parca if ch.isalnum() or ch in "'’").strip("'’")
                    if m:
                        b = max(0.0, min(float(w.start), sure))
                        p = getattr(w, "probability", None)
                        sonuc.append(Kelime(m, round(b, 3), round(max(b, min(float(w.end), sure)), 3),
                                            None if p is None else round(float(p), 3)))
        return sonuc

    def yaz(self, ornekler: np.ndarray) -> list[Kelime]:
        if ornekler.size < SR * self.EN_KISA_SN:
            return []
        return self._coz(ornekler, vad=False)

    def yaz_toplu(self, ornekler: np.ndarray, araliklar: list[tuple[float, float]],
                  pay_sn: float = 1.0) -> list[list[Kelime]]:
        """Bütün sesi TEK seferde çözer, kelimeleri bölütlere dağıtır (zamanlar bölüt başına göre).
        Whisper her çağrıda 30 sn'lik pencere işlediği için bölüt bölüt çözmek çok yavaştı; ayrıca bağlam artar.
        Hiçbir bölüte düşmeyen kelime pay_sn içindeki en yakın bölüte verilir, daha uzaktaysa atılır."""
        out: list[list[Kelime]] = [[] for _ in araliklar]
        if not araliklar or ornekler.size < SR * self.EN_KISA_SN:
            return out
        for k in self._coz(ornekler, vad=True):
            orta = (k.bas + k.bit) / 2
            uzaklik = [0.0 if b <= orta <= e else min(abs(orta - b), abs(orta - e)) for b, e in araliklar]
            j = min(range(len(araliklar)), key=lambda i: (uzaklik[i], i))
            if uzaklik[j] > pay_sn:
                continue
            b, e = araliklar[j]
            sure = max(0.0, e - b)
            kb = min(max(0.0, k.bas - b), sure)
            out[j].append(Kelime(k.metin, round(kb, 3), round(min(max(kb, k.bit - b), sure), 3), k.olasilik))
        return out


def bolutleri_yaz(stt: Stt, ornekler: np.ndarray, araliklar: list[tuple[float, float]]) -> list[list[Kelime]]:
    """Her (bas, bit) aralığının kelimeleri (aralık başına göre zamanlı). Motor toplu çözebiliyorsa (Whisper) tek
    seferde, yoksa (mihu) bölüt bölüt."""
    if hasattr(stt, "yaz_toplu"):
        return stt.yaz_toplu(ornekler, araliklar)
    return [stt.yaz(ornekler[int(b * SR): int(e * SR)]) for b, e in araliklar]


class SessizStt:
    """Model yokken (geliştirme/test) boş sonuç verir; sistemin geri kalanı çalışır."""
    ad = "yok"

    def yaz(self, ornekler: np.ndarray) -> list[Kelime]:
        return []


def whisper_modeli(istenen: str | None, kok: Path) -> str:
    """WHISPER_MODEL verilmediyse: önce whisper-tel2-ct2 (K-030), sonra whisper-tel-ct2, yoksa large-v3-turbo."""
    if istenen:
        return istenen
    for ad in ("whisper-tel2-ct2", "whisper-tel-ct2"):
        kendi = kok / "modeller" / ad
        if (kendi / "model.bin").exists():
            return str(kendi)
    return "large-v3-turbo"


def stt_kur(motor: str, model_dir: str, is_parcacigi: int, whisper_model: str | None = None,
            whisper_cihaz: str = "auto", whisper_is_parcacigi: int = 0, whisper_isin: int = 5,
            whisper_ipucu: str | None = None) -> Stt:
    if motor == "whisper":
        model = whisper_modeli(whisper_model, Path(__file__).resolve().parents[2])
        try:
            return WhisperStt(model, whisper_cihaz, whisper_is_parcacigi, isin=whisper_isin, ipucu=whisper_ipucu)
        except ImportError:
            log.warning("faster-whisper kurulu değil (pip install faster-whisper); mihu ile devam")
            return MihuStt(model_dir, is_parcacigi)
        except Exception as e:  # model klasörü yok ve indirilemedi (internetsiz sunucu, modeller indirilmemiş)
            if Path(model).exists():
                raise
            raise RuntimeError(
                f"ses tanıma modeli bulunamadı: {model}. Önce modelleri indirin: python src/modelleri_indir.py "
                "(ya da WHISPER_MODEL ile model klasörünü verin; modelsiz denemek için STT_MOTORU=yok). "
                f"Ayrıntı: {type(e).__name__}: {str(e)[:200]}") from e
    if motor == "mihu":
        return MihuStt(model_dir, is_parcacigi)
    if motor == "yok":
        return SessizStt()
    raise ValueError(f"bilinmeyen STT motoru: {motor} (whisper | mihu | yok)")
