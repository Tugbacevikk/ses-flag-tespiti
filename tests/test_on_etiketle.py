import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import on_etiketle as o  # noqa: E402


def test_anlasmazlik_ayrilir(tmp_path, monkeypatch):
    d = tmp_path / "ses.jsonl"
    satirlar = [
        {"id": "a_00", "tokenler": "kargom hala gelmedi".split(), "etiketler": ["B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]},
        {"id": "b_00", "tokenler": "kurul düzenlemeyi iptal etti".split(), "etiketler": ["O", "O", "B-IPTAL", "L-IPTAL"]},
    ]
    d.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in satirlar), encoding="utf-8")
    cevap = [([{"tur": "SIKAYET", "bas": 0, "bit": 2}], 0), ([], 0)]
    monkeypatch.setattr(o, "openai_llm", lambda *_: None)
    monkeypatch.setattr(o, "toplu_etiketle", lambda *_: cevap)
    monkeypatch.setattr(sys, "argv", ["x", str(d)])
    o.main()
    k = [json.loads(l) for l in (tmp_path / "ses_kontrollu.jsonl").open(encoding="utf-8")]
    assert k[0]["kontrol"] is True
    assert k[1]["kontrol"] is False and k[1]["etiketler"] == ["O"] * 4 and k[1]["model_onerisi"][2] == "B-IPTAL"
