import io
import random
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ses_uret import SR, telefon_boz  # noqa: E402
from whisper_egit import LORA_HEDEF, TelefonVeri, cv_oku, ses_coz, topla  # noqa: E402


def _sinus(sn=1.0, oran=SR):
    t = np.arange(int(sn * oran)) / oran
    return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def _wav_bayt(x, oran):
    import soundfile as sf

    b = io.BytesIO()
    sf.write(b, x, oran, format="WAV")
    return b.getvalue()


@pytest.mark.parametrize("zorluk", ["kolay", "orta", "zor"])
def test_telefon_boz_uzunluk_ve_sinir(zorluk):
    x = _sinus()
    cagrildi = []

    def arka():
        cagrildi.append(1)
        return _sinus(0.5)

    for tohum in range(5):
        y = telefon_boz(x, zorluk, random.Random(tohum), np.random.default_rng(tohum), diger=arka)
        assert y.shape == x.shape and y.dtype == np.float32
        assert np.isfinite(y).all() and np.abs(y).max() <= 1.0
    if zorluk != "zor":
        assert not cagrildi  # arka konuşma yalnız "zor"da ve gerekince üretilir


def test_ses_coz_yeniden_orneklenir():
    x = ses_coz(_wav_bayt(_sinus(1.0, 8000), 8000))
    assert abs(len(x) - SR) < 50


def test_cv_oku_suzgec(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    b = _wav_bayt(_sinus(0.5), SR)
    t = pa.table({
        "audio": [{"bytes": b, "path": "a"}, {"bytes": b, "path": "b"}, {"bytes": b, "path": "c"},
                  {"bytes": b, "path": "d"}],
        "transcription": ["merhaba dünya", "kötü oy", "", "çok uzun"],
        "duration": [0.5, 0.5, 0.5, 40.0],
        "up_votes": [2, 0, 2, 2],
        "down_votes": [0, 3, 0, 0],
    })
    pq.write_table(t, tmp_path / "x.parquet")
    o = cv_oku(tmp_path / "x.parquet")
    assert [x["metin"] for x in o] == ["merhaba dünya"]


def test_topla_doldurur_ve_baslangici_atar():
    import torch

    b = topla([{"input_features": np.zeros((4, 6)), "labels": [9, 1, 2, 3]},
               {"input_features": np.ones((4, 6)), "labels": [9, 5]}], baslangic_id=9)
    assert b["input_features"].shape == (2, 4, 6)
    assert b["labels"].tolist() == [[1, 2, 3], [5, -100, -100]]
    assert b["labels"].dtype == torch.long


class _SahteIslemci:
    class feature_extractor:  # noqa: N801
        @staticmethod
        def __call__(x, sampling_rate):  # pragma: no cover — sınıf üzerinden çağrılmaz
            pass

    def __init__(self):
        class FE:
            def __call__(self, x, sampling_rate):
                class R:
                    input_features = [np.asarray(x[:10], dtype=np.float32)]
                return R()

        class Tok:
            def __call__(self, metin):
                class R:
                    input_ids = [1] + [len(k) for k in metin.split()] + [2]
                return R()

        self.feature_extractor, self.tokenizer = FE(), Tok()


def test_dogrulama_bozulmasi_sabit_egitimde_degisken():
    o = [{"ses": _wav_bayt(_sinus(0.5), SR), "metin": "bir iki"} for _ in range(3)]
    sabit = TelefonVeri(o, _SahteIslemci(), temiz_orani=0.0, sabit=True)
    assert np.allclose(sabit[1]["input_features"], sabit[1]["input_features"])
    degisken = TelefonVeri(o, _SahteIslemci(), temiz_orani=0.0)
    farkli = any(not np.allclose(degisken[0]["input_features"], degisken[0]["input_features"]) for _ in range(5))
    assert farkli
    assert sabit[0]["labels"] == [1, 3, 3, 2]


def test_lora_kucuk_whisper_bir_adim():
    """LoRA hedef katman adları Whisper'da var ve bir eğitim adımı çalışır (indirme yok, rastgele küçük model)."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("peft")
    from peft import LoraConfig, get_peft_model
    from transformers import WhisperConfig, WhisperForConditionalGeneration

    cfg = WhisperConfig(vocab_size=60, num_mel_bins=8, d_model=16, encoder_layers=1, decoder_layers=1,
                        encoder_attention_heads=2, decoder_attention_heads=2, encoder_ffn_dim=32, decoder_ffn_dim=32,
                        max_source_positions=10, max_target_positions=20, decoder_start_token_id=1,
                        pad_token_id=0, eos_token_id=2, bos_token_id=1)
    m = WhisperForConditionalGeneration(cfg)
    m = get_peft_model(m, LoraConfig(r=4, lora_alpha=8, target_modules=LORA_HEDEF))
    b = topla([{"input_features": np.random.rand(8, 20), "labels": [1, 5, 6, 2]},
               {"input_features": np.random.rand(8, 20), "labels": [1, 7, 2]}], baslangic_id=1)
    kayip = m(**b).loss
    kayip.backward()
    egitilen = [p for p in m.parameters() if p.requires_grad]
    assert egitilen and all(p.grad is not None for p in egitilen)


def test_main_kucuk_model_iki_adim(tmp_path, monkeypatch):
    """Eğitim döngüsü (TrainingArguments, Trainer, LoRA, birleştirip kaydetme) uçtan uca: indirme yok."""
    pytest.importorskip("peft")
    import whisper_egit
    from peft import LoraConfig, get_peft_model
    from transformers import WhisperConfig, WhisperForConditionalGeneration

    o = [{"ses": _wav_bayt(_sinus(0.3), SR), "metin": "bir iki üç"} for _ in range(6)]
    monkeypatch.setattr(whisper_egit, "cv_indir", lambda bolum: bolum)
    monkeypatch.setattr(whisper_egit, "cv_oku", lambda yol, en_cok=0, **k: o[: en_cok or None])

    class Islemci(_SahteIslemci):
        def __init__(self):
            super().__init__()

            class FE:
                def __call__(self, x, sampling_rate):
                    class R:
                        input_features = [np.random.rand(8, 20).astype(np.float32)]
                    return R()

            self.feature_extractor = FE()

        def save_pretrained(self, d):
            Path(d, "islemci.ok").write_text("1")

    def hazirla(model_adi, yontem, lora_r, cuda, katman=0):
        cfg = WhisperConfig(vocab_size=60, num_mel_bins=8, d_model=16, encoder_layers=1, decoder_layers=1,
                            encoder_attention_heads=2, decoder_attention_heads=2, encoder_ffn_dim=32,
                            decoder_ffn_dim=32, max_source_positions=10, max_target_positions=20,
                            decoder_start_token_id=1, pad_token_id=0, eos_token_id=2, bos_token_id=1)
        m = get_peft_model(WhisperForConditionalGeneration(cfg), LoraConfig(r=4, lora_alpha=8, target_modules=LORA_HEDEF))
        return m, Islemci()

    monkeypatch.setattr(whisper_egit, "model_hazirla", hazirla)
    cikti = tmp_path / "w"
    monkeypatch.setattr(sys, "argv", ["x", "--cikti", str(cikti), "--adim", "2", "--batch", "2", "--birikim", "1",
                                      "--kontrol", "1", "--isci", "0", "--dogrulama-adet", "2"])
    whisper_egit.main()
    assert (cikti / "config.json").exists() and (cikti / "islemci.ok").exists()
    assert not any("lora" in p.name for p in cikti.iterdir())  # LoRA modele katıldı


def test_whisper_olc_tablo(monkeypatch, capsys):
    import whisper_olc

    o = [{"ses": _wav_bayt(_sinus(0.3), SR), "metin": f"kelime {i}"} for i in range(4)]
    monkeypatch.setattr(whisper_olc, "cv_indir", lambda b: b)
    monkeypatch.setattr(whisper_olc, "cv_oku", lambda yol: o)
    monkeypatch.setattr(whisper_olc, "tanimlayici", lambda ad, cihaz, isin=5: (lambda x: "kelime 1"))
    monkeypatch.setattr(sys, "argv", ["x", "sahte", "--adet", "4", "--ornek", "0"])
    whisper_olc.main()
    cikti = capsys.readouterr().out
    assert "temiz" in cikti and "telefon" in cikti and "sahte" in cikti


def _minik_whisper(katman=4):
    from transformers import WhisperConfig, WhisperForConditionalGeneration

    cfg = WhisperConfig(vocab_size=60, num_mel_bins=8, d_model=16, encoder_layers=katman, decoder_layers=1,
                        encoder_attention_heads=2, decoder_attention_heads=2, encoder_ffn_dim=32, decoder_ffn_dim=32,
                        max_source_positions=10, max_target_positions=20, decoder_start_token_id=1,
                        pad_token_id=0, eos_token_id=2, bos_token_id=1)
    return WhisperForConditionalGeneration(cfg)


def test_encoder_buda_ilk_son_korunur():
    pytest.importorskip("torch")
    from whisper_egit import encoder_buda

    m = _minik_whisper(8)
    ilk, son = m.model.encoder.layers[0], m.model.encoder.layers[7]
    assert encoder_buda(m, 4) == [0, 2, 5, 7]
    assert len(m.model.encoder.layers) == 4 and m.config.encoder_layers == 4
    assert m.model.encoder.layers[0] is ilk and m.model.encoder.layers[-1] is son
    b = topla([{"input_features": np.random.rand(8, 20), "labels": [1, 5, 2]}], baslangic_id=1)
    assert m(**b).loss is not None  # budanmış model çalışır


def test_kd_kaybi():
    torch = pytest.importorskip("torch")
    from whisper_egit import kd_kaybi

    t = torch.randn(2, 3, 10)
    et = torch.tensor([[5, 6, -100], [7, -100, -100]])
    assert kd_kaybi(t.clone(), t, et).abs().item() < 1e-5      # aynı dağılım: kayıp 0
    assert kd_kaybi(torch.randn(2, 3, 10), t, et).item() > 0
    assert kd_kaybi(torch.randn(2, 3, 12), t, et).item() > 0     # sözlük farkı: ortak kısım
    assert kd_kaybi(t, t, torch.full((2, 3), -100)).item() == 0


def test_damitma_main_iki_adim(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    import transformers
    import whisper_egit

    ogretmen = tmp_path / "ogretmen"
    _minik_whisper(4).save_pretrained(ogretmen)
    o = [{"ses": _wav_bayt(_sinus(0.3), SR), "metin": "bir iki"} for _ in range(6)]
    monkeypatch.setattr(whisper_egit, "cv_indir", lambda bolum: bolum)
    monkeypatch.setattr(whisper_egit, "cv_oku", lambda yol, en_cok=0, **k: o[: en_cok or None])

    class Islemci(_SahteIslemci):
        def __init__(self):
            super().__init__()

            class FE:
                def __call__(self, x, sampling_rate):
                    class R:
                        input_features = [np.random.rand(8, 20).astype(np.float32)]
                    return R()

            self.feature_extractor = FE()

            class Tok:
                def __call__(self, metin):
                    class R:
                        input_ids = [1, 5, 6, 2]
                    return R()

                def set_prefix_tokens(self, **k):
                    pass

            self.tokenizer = Tok()

        def save_pretrained(self, d):
            Path(d, "islemci.ok").write_text("1")

    monkeypatch.setattr(transformers.WhisperProcessor, "from_pretrained", classmethod(lambda cls, *a, **k: Islemci()))
    cikti = tmp_path / "ogrenci"
    monkeypatch.setattr(sys, "argv", ["x", "--model", str(ogretmen), "--ogretmen", str(ogretmen), "--ogrenci-katman", "2",
                                      "--yontem", "tam", "--cikti", str(cikti), "--adim", "2", "--batch", "2",
                                      "--birikim", "1", "--kontrol", "1", "--isci", "0", "--dogrulama-adet", "2"])
    whisper_egit.main()
    import json as _j

    assert _j.loads((cikti / "config.json").read_text())["encoder_layers"] == 2


def test_yodas_metinleri_test_videolari_ve_sarkilar_atilir():
    from whisper_egit import yodas_metinleri

    satirlar = ["AAAAAAAAAAA-00001 merhaba bu bir deneme cümlesi", "BBBBBBBBBBB-00001 bu video test kümesinde var",
                "CCCCCCCCCCC-00002 ♪ şarkı sözü ♪ la la", "DDDDDDDDDDD-00003 kısa", "bozuk"]
    m = yodas_metinleri(satirlar, {"BBBBBBBBBBB"})
    assert m == {"AAAAAAAAAAA-00001": "merhaba bu bir deneme cümlesi"}


def test_dislanan_videolar_iki_kaynak(tmp_path):
    import json as _j

    from whisper_egit import dislanan_videolar

    b = tmp_path / "bulunan.jsonl"
    b.write_text(_j.dumps({"video": "AAAAAAAAAAA"}) + "\n" + _j.dumps({"video": ""}) + "\n", encoding="utf-8")
    liste = tmp_path / "liste.txt"
    liste.write_text("# yorum\nBBBBBBBBBBB\n\n", encoding="utf-8")
    assert dislanan_videolar(b, liste) == {"AAAAAAAAAAA", "BBBBBBBBBBB"}
    assert dislanan_videolar(tmp_path / "yok.jsonl", liste) == {"BBBBBBBBBBB"}
    assert dislanan_videolar(tmp_path / "yok.jsonl", tmp_path / "yok.txt") == set()
