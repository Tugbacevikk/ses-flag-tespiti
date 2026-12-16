import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sablon_veri import uret  # noqa: E402


def test_sablon_gecerli_ve_baglamli():
    s = uret(100, 1, surum=6)
    assert len(s) == 200 and len({x["id"] for x in s}) == 200
    for t, m in zip(s[::2], s[1::2]):
        assert t["konusmaci"] == "TEMSILCI" and set(t["etiketler"]) == {"O"}
        assert t["id"][:-3] == m["id"][:-3] and m["id"].endswith("_01")
        assert len(m["tokenler"]) == len(m["etiketler"])
    turler = {e.split("-", 1)[1] for m in s[1::2] for e in m["etiketler"] if e != "O"}
    assert turler == {"SIKAYET", "IPTAL", "IADE"}  # v4: koşullu tehdit, kısa emir, dolaylı iade/değişim
    assert any(set(m["etiketler"]) == {"O"} for m in s[1::2])  # olumlu cevaplar flag'siz


def test_v7_v6_kismini_degistirmez_ve_olumsuzlari_ekler():
    v6, v7 = uret(200, 3, surum=6), uret(200, 3, surum=7)
    assert len(v7) == 2 * 256
    musteri7 = v7[1::2]
    for m in musteri7:
        assert len(m["tokenler"]) == len(m["etiketler"])
    # olumsuz kalıplar O; "ama" + sorun: yalnız sorun ŞİKAYET
    assert any(m["tokenler"][-1] in ("istemiyorum", "değilim", "yok") and set(m["etiketler"]) == {"O"} for m in musteri7)
    ama = [m for m in musteri7 if "ama" in m["tokenler"] and m["etiketler"][m["tokenler"].index("ama")] == "O"
           and any(e != "O" for e in m["etiketler"])]
    assert ama and all(e == "O" for m in ama for e in m["etiketler"][: m["tokenler"].index("ama") + 1])
    # v6 kısmı aynı tohumla aynı cümleler (yalnız rastgele â→a düzleştirmesi farklı düşebilir)
    assert [m["etiketler"] for m in v7[: len(v6)]] == [m["etiketler"] for m in v6]


def test_olumsuzluk_test_cumleleri_sablonda_birebir_yok():
    from olumsuzluk_olc import CUMLELER, CUMLELER2

    uretilen = {" ".join(m["tokenler"]) for m in uret(4000, 5, surum=7)[1::2]}
    testler = {c for d in (CUMLELER, CUMLELER2) for v in d.values() for c in v}
    assert not (uretilen & testler)
    set2 = {c for v in CUMLELER2.values() for c in v}
    assert not any(c in u for c in set2 for u in uretilen)  # set 2 hiçbir şablon cümlesinin içinde geçmez
