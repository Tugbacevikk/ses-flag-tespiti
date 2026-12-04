from types import SimpleNamespace as NS

import numpy as np

from flagapi.stt import SR, WhisperStt, stt_kur, whisper_modeli


class SahteWhisper:
    def __init__(self, bolutler):
        self.bolutler, self.cagri = bolutler, []

    def transcribe(self, x, **k):
        self.cagri.append(k)
        return iter(self.bolutler), None


def _kelime(w, b, e):
    return NS(word=w, start=b, end=e)


def test_whisper_kelimeleri_mihu_bicimine():
    seg = NS(no_speech_prob=0.01, avg_logprob=-0.2, compression_ratio=1.2,
             words=[_kelime(" İstikbal'den", 0.1, 0.6), _kelime(" memnun", 0.6, 0.9), _kelime(" kaldınız", 0.9, 1.3),
                    _kelime(" mı?", 1.3, 1.5), _kelime(" FETÖ'ye", 1.6, 2.0), _kelime(" 442", 2.0, 9.0)])
    m = SahteWhisper([seg])
    stt = WhisperStt("x", tanimlayici=m)
    k = stt.yaz(np.zeros(SR * 3, np.float32))
    assert [w.metin for w in k] == ["istikbal'den", "memnun", "kaldınız", "mı", "fetö'ye", "442"]
    assert k[-1].bit == 3.0  # ses süresini aşmaz
    assert m.cagri[0]["language"] == "tr" and m.cagri[0]["word_timestamps"]


def test_uydurma_ve_cok_kisa_bolut_atilir():
    uydurma = NS(no_speech_prob=0.9, avg_logprob=-1.5, compression_ratio=1.0, words=[_kelime(" Altyazı", 0, 1)])
    tekrar = NS(no_speech_prob=0.0, avg_logprob=-0.1, compression_ratio=3.0, words=[_kelime(" evet", 0, 1)])
    iyi = NS(no_speech_prob=0.0, avg_logprob=-0.1, compression_ratio=1.0, words=[_kelime(" alo", 0, 0.4)])
    stt = WhisperStt("x", tanimlayici=SahteWhisper([uydurma, tekrar, iyi]))
    assert [w.metin for w in stt.yaz(np.zeros(SR, np.float32))] == ["alo"]
    assert stt.yaz(np.zeros(int(SR * 0.1), np.float32)) == []


def test_model_secimi(tmp_path):
    assert whisper_modeli("benim", tmp_path) == "benim"
    assert whisper_modeli(None, tmp_path) == "large-v3-turbo"
    d = tmp_path / "modeller" / "whisper-tel-ct2"
    d.mkdir(parents=True)
    (d / "model.bin").write_bytes(b"0")
    assert whisper_modeli(None, tmp_path) == str(d)


def test_yok_motoru():
    assert stt_kur("yok", "", 1).ad == "yok"
