import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import dil_modeli as d  # noqa: E402


def test_kendi_sozluk_turkce_harfleri_bilir(tmp_path, monkeypatch):
    derlem = tmp_path / "derlem.txt"
    derlem.write_text("\n".join(["internetim çalışmıyor faturam yüksek"] * 20), encoding="utf-8")
    monkeypatch.setattr(d, "DERLEM", derlem)
    tok = d.tokenizer_kur(300)
    parcalar = tok.encode("Üç gündür İNTERNETİM yok, aboneliğimi iptal edeceğim").tokens
    assert "[UNK]" not in parcalar and parcalar[0] == "[CLS]" and parcalar[-1] == "[SEP]"
    # büyük harf Türkçe kurala göre küçültülür (İ→i, I→ı)
    assert tok.encode("İNTERNETİM").tokens == tok.encode("internetim").tokens
    assert tok.encode("IŞIK").tokens == tok.encode("ışık").tokens
