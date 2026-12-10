import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ornek_veri_paketle as o  # noqa: E402


def _ses(klasor: Path, ad: str, sentetik: bool = True) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / f"{ad}.wav").write_bytes(b"RIFF")
    if sentetik:
        (klasor / f"{ad}.json").write_text(json.dumps({"hat": "alaw", "kanallar": ["MUSTERI"], "siralar": []}))


def test_yalniz_sentetik_ses_alinir(tmp_path):
    v = tmp_path / "data"
    _ses(v / "ses_test2", "t2n_00000")
    _ses(v / "ses_test2", "yabanci", sentetik=False)          # json yok → gerçek olabilir
    _ses(v / "youtube_cagrilar", "x")                          # yasak klasör, json olsa bile
    _ses(v / "stt_gercek" / "telefon", "y")
    (v / "ses_test2" / "bozuk.wav").write_bytes(b"RIFF")
    (v / "ses_test2" / "bozuk.json").write_text('{"id": 1}')  # ses_uret biçimi değil
    bulunan = [p.name for p in o.sesleri_bul(v)]
    assert bulunan == ["t2n_00000.wav"]
    z, n = o.paketle_ses(v, tmp_path)
    assert n == 1
    adlar = set(zipfile.ZipFile(z).namelist())
    assert adlar == {"BENIOKU.txt", "ses_test2/t2n_00000.wav", "ses_test2/t2n_00000.json"}


def test_diyaloglar_kisisel_veri_cikarilir(tmp_path):
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    satir = {"id": "a", "diyalog_modeli": "m", "siralar": []}
    (raw / "diyaloglar.jsonl").write_text(
        json.dumps(satir) + "\n" + json.dumps({**satir, "id": "b", "kisisel_veri": True}) + "\n")
    (raw / "youtube.jsonl").write_text(json.dumps({"id": "c", "siralar": []}) + "\n")  # LLM üretimi değil
    z, n, at = o.paketle_metin(tmp_path / "data", tmp_path)
    assert (n, at) == (1, 1)
    zf = zipfile.ZipFile(z)
    assert set(zf.namelist()) == {"BENIOKU.txt", "diyaloglar.jsonl"}
    assert '"id": "b"' not in zf.read("diyaloglar.jsonl").decode()
