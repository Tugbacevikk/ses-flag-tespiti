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
    d2 = tmp_path / "modeller" / "whisper-tel2-ct2"
    d2.mkdir(parents=True)
    (d2 / "model.bin").write_bytes(b"0")
    assert whisper_modeli(None, tmp_path) == str(d2)


def test_yok_motoru():
    assert stt_kur("yok", "", 1).ad == "yok"


def test_toplu_cozum_tek_cagri_ve_bolutlere_dagitim():
    from flagapi.stt import bolutleri_yaz

    seg = NS(no_speech_prob=0.0, avg_logprob=-0.1, compression_ratio=1.0,
             words=[_kelime(" alo", 0.2, 0.5), _kelime(" iyi", 3.1, 3.3), _kelime(" günler", 3.3, 3.8),
                    _kelime(" iptal", 6.4, 6.9), _kelime(" uzak", 12.0, 12.3)])
    m = SahteWhisper([seg])
    stt = WhisperStt("x", tanimlayici=m)
    sonuc = bolutleri_yaz(stt, np.zeros(SR * 14, np.float32), [(0.0, 1.0), (3.0, 4.0), (5.0, 6.0)])
    assert len(m.cagri) == 1 and m.cagri[0]["vad_filter"] is True
    assert [[k.metin for k in b] for b in sonuc] == [["alo"], ["iyi", "günler"], ["iptal"]]  # "iptal" 0,65 sn dışarıda
    assert sonuc[1][0].bas == 0.1 and sonuc[2][0].bas <= 1.0  # bölüt başına göre, bölüt süresini aşmaz


def test_mihu_gibi_motorda_bolut_bolut():
    from flagapi.stt import Kelime, bolutleri_yaz

    class Basit:
        ad = "basit"

        def __init__(self):
            self.n = 0

        def yaz(self, x):
            self.n += 1
            return [Kelime(str(len(x)), 0, 0.1)]

    b = Basit()
    sonuc = bolutleri_yaz(b, np.zeros(SR * 3, np.float32), [(0, 1), (1.5, 2)])
    assert b.n == 2 and [s[0].metin for s in sonuc] == [str(SR), str(SR // 2)]


def test_ct2_klasor_tamamla(tmp_path):
    import json

    from flagapi.stt import ct2_klasor_tamamla

    d = tmp_path / "whisper-tel-ct2"
    d.mkdir()
    (d / "model.bin").write_bytes(b"0")
    ct2_klasor_tamamla(d)
    assert json.loads((d / "preprocessor_config.json").read_text())["feature_size"] == 128
    (d / "preprocessor_config.json").write_text('{"feature_size": 80}')
    ct2_klasor_tamamla(d)  # varsa dokunmaz
    assert json.loads((d / "preprocessor_config.json").read_text())["feature_size"] == 80


def test_uzun_sira_pencereli_etiketlenir():
    from flagapi.flag import pencereli_etiketle

    gorulen = []

    def sahte(cumleler, baglamlar=None):  # 128 alt-kelime sınırı gibi: ilk 45 kelimeden sonrasını göremez
        gorulen.extend(len(c) for c in cumleler)
        return [["U-KUFUR" if w == "ulan" and j < 45 else "O" for j, w in enumerate(c)] for c in cumleler]

    uzun = ["kelime"] * 90 + ["ulan"] + ["kelime"] * 9
    kisa = ["ulan", "dedi"]
    sonuc = pencereli_etiketle(sahte, [uzun, kisa])
    assert sonuc[0][90] == "U-KUFUR" and sonuc[0].count("O") == 99  # sonda da bulundu
    assert sonuc[1] == ["U-KUFUR", "O"]
    assert max(gorulen) <= 40


def test_pencere_birlesimi_obek_bozmaz():
    from flagapi.flag import pencereli_etiketle

    def sahte(cumleler, baglamlar=None):
        return [["B-SIKAYET" if j == 0 else "I-SIKAYET" if j < len(c) - 1 else "L-SIKAYET" for j in range(len(c))]
                for c in cumleler]

    sonuc = pencereli_etiketle(sahte, [["a"] * 70])[0]
    assert sonuc[0] == "B-SIKAYET" and sonuc[-1] == "L-SIKAYET" and all(e == "I-SIKAYET" for e in sonuc[1:-1])


def test_pencere_baglami_onceki_sira_ve_ayni_siranin_oncesi():
    from flagapi.flag import pencereli_etiketle

    goruldu = []

    def sahte(cumleler, baglamlar):
        goruldu.extend(zip([c[0] for c in cumleler], baglamlar))
        return [["O"] * len(c) for c in cumleler]

    uzun = [f"k{i}" for i in range(50)]
    pencereli_etiketle(sahte, [["memnun", "mı"], ["yok", "kalmadım"], uzun],
                       [[], ["memnun", "mı"], ["yok", "kalmadım"]], pencere=30, adim=15)
    d = dict(goruldu)
    assert d["memnun"] == [] and d["yok"] == ["memnun", "mı"] and d["k0"] == ["yok", "kalmadım"]
    assert d["k15"] == [f"k{i}" for i in range(0, 15)]  # 2. pencere: aynı sıranın önceki kelimeleri


def test_whisper_kelime_olasiligi_tasinir():
    seg = NS(no_speech_prob=0.0, avg_logprob=-0.2, compression_ratio=1.2,
             words=[NS(word=" fatura", start=0.1, end=0.5, probability=0.912345), NS(word=" yüksek", start=0.5, end=0.9)])
    k = WhisperStt("x", tanimlayici=SahteWhisper([seg])).yaz(np.zeros(SR * 2, np.float32))
    assert [(w.metin, w.olasilik) for w in k] == [("fatura", 0.912), ("yüksek", None)]
