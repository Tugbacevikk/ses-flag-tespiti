import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sablon_veri import uret  # noqa: E402


def test_sablon_gecerli_ve_baglamli():
    s = uret(100, 1)
    assert len(s) == 200 and len({x["id"] for x in s}) == 200
    for t, m in zip(s[::2], s[1::2]):
        assert t["konusmaci"] == "TEMSILCI" and set(t["etiketler"]) == {"O"}
        assert t["id"][:-3] == m["id"][:-3] and m["id"].endswith("_01")
        assert len(m["tokenler"]) == len(m["etiketler"])
    turler = {e.split("-", 1)[1] for m in s[1::2] for e in m["etiketler"] if e != "O"}
    assert turler == {"SIKAYET", "IPTAL", "IADE"}  # v4: koşullu tehdit, kısa emir, dolaylı iade/değişim
    assert any(set(m["etiketler"]) == {"O"} for m in s[1::2])  # olumlu cevaplar flag'siz
