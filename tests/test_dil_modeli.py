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


def test_tam_kelime_maskeleme_parcalari_birlikte_gizler(tmp_path, monkeypatch):
    from transformers import PreTrainedTokenizerFast

    derlem = tmp_path / "derlem.txt"
    derlem.write_text("\n".join(["aboneliğimi iptal edeceğim internetim çalışmıyor"] * 30), encoding="utf-8")
    monkeypatch.setattr(d, "DERLEM", derlem)
    tok = PreTrainedTokenizerFast(tokenizer_object=d.tokenizer_kur(60), unk_token="[UNK]", pad_token="[PAD]",
                                  cls_token="[CLS]", sep_token="[SEP]", mask_token="[MASK]")
    m = d.TamKelimeMaskeleyici(tok, oran=0.5, tohum=1)
    ornek = [tok("aboneliğimi iptal edeceğim"), tok("internetim çalışmıyor")]
    toplu = m(ornek)
    assert toplu["labels"].shape == toplu["input_ids"].shape
    for b, o in enumerate(ornek):
        ids = o["input_ids"]
        parcalar = tok.convert_ids_to_tokens(ids)
        gizli = [j for j in range(len(ids)) if toplu["labels"][b, j] != -100]
        assert gizli, "en az bir kelime gizlenmeli"
        for j in gizli:  # gizlenen bir parçanın kelimedeki komşu parçaları da gizli
            if j + 1 < len(ids) and parcalar[j + 1].startswith("##"):
                assert j + 1 in gizli
            if parcalar[j].startswith("##"):
                assert j - 1 in gizli
        assert all(toplu["labels"][b, j] == ids[j] for j in gizli)
