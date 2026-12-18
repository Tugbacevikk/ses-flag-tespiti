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
    from olumsuzluk_olc import SETLER

    uretilen = {" ".join(m["tokenler"]) for m in uret(4000, 5, surum=10)[1::2]}
    testler = {c for d in SETLER.values() for v in d.values() for c in v}
    assert not (uretilen & testler)
    # set 2 ve 4 hiçbir şablon cümlesinin içinde de geçmez (set 3'ün iki kısa kontrol cümlesi v4 şablonlarında
    # parça olarak geçiyor: "kargom hala gelmedi"; set 3 yalnız birebir denetlenir)
    bagimsiz = {c for k in ("2", "4") for v in SETLER[k].values() for c in v}
    assert not [c for c in bagimsiz for u in uretilen if c in u]


def test_v8_bekleyen_talep_ve_sitem_ayri_obek():
    v7, v8 = uret(500, 2, surum=7), uret(500, 2, surum=8)
    assert [m["etiketler"] for m in v8[: len(v7)]] == [m["etiketler"] for m in v7]  # v7 kısmı aynı
    yeni = v8[len(v7) + 1::2]
    ikili = [m for m in yeni if any(e.endswith("-SIKAYET") for e in m["etiketler"])
             and any(e.endswith(("-IADE", "-IPTAL")) for e in m["etiketler"])]
    assert ikili  # "iade talebim | hala sonuçlanmadı"
    for m in ikili:  # talep önce, sitem sonra; ikisi de düzgün BILOU
        ilk = next(i for i, e in enumerate(m["etiketler"]) if e != "O")
        assert m["etiketler"][ilk].split("-")[1] in ("IADE", "IPTAL") and m["etiketler"][ilk][0] in "BU"
    assert any(set(m["etiketler"]) == {"O"} and "teşekkürler" in m["tokenler"] for m in yeni) or \
        any(set(m["etiketler"]) == {"O"} for m in yeni)  # tamamlanmış iade/iptal flag değil


def test_v9_v8_kismini_degistirmez_ve_yeni_kaliplar():
    v8, v9 = uret(500, 2, surum=8), uret(500, 2, surum=9)
    assert [m["etiketler"] for m in v9[: len(v8)]] == [m["etiketler"] for m in v8]
    yeni = v9[len(v8) + 1::2]
    for m in yeni:
        assert len(m["tokenler"]) == len(m["etiketler"])
    metin = [(" ".join(m["tokenler"]), m["etiketler"]) for m in yeni]
    # "defolu" hiçbir zaman KÜFÜR değil
    assert all(not any(e.endswith("-KUFUR") for e in e_) for c, e_ in metin if "defolu" in c)
    assert any("defolu" in c and set(e_) == {"O"} for c, e_ in metin)
    # ettirgen / ayrılma istekleri İPTAL, edilgen bekleyen iade İADE
    assert any("kapattırmak" in c and any(e.endswith("-IPTAL") for e in e_) for c, e_ in metin)
    assert any("iade edilmedi" in c and any(e.endswith("-IADE") for e in e_) for c, e_ in metin)


def test_v10_v9_kismini_degistirmez():
    v9, v10 = uret(500, 2, surum=9), uret(500, 2, surum=10)
    assert [m["etiketler"] for m in v10[: len(v9)]] == [m["etiketler"] for m in v9]
    yeni = [(" ".join(m["tokenler"]), m["etiketler"]) for m in v10[len(v9) + 1::2]]
    assert all(len(c.split()) == len(e) for c, e in yeni)
    assert any("başvurum" in c and any(x.endswith("-IADE") for x in e) and any(x.endswith("-SIKAYET") for x in e)
               for c, e in yeni)
    assert any("şikayetçi olurum" in c and e[-1].endswith("-SIKAYET") for c, e in yeni) or \
        any("şikayet" in c for c, _ in yeni)


def test_v10_anlam_olcum_cumleleri_sablonda_yok():
    """anlam_olc.py'nin yapay ölçüm cümleleri (teşekkür/övgü) şablon cümlelerinin içinde geçmez."""
    from anlam_olc import GRUPLAR

    uretilen = [" ".join(m["tokenler"]) for m in uret(4000, 5, surum=10)[1::2]]
    olcum = [c for g in ("olumlu", "kalip", "alayci", "olumsuz") for c in GRUPLAR[g] if len(c.split()) >= 3]
    assert not [c for c in olcum for u in uretilen if c in u]
    ovgu = [m for m in uret(500, 2, surum=10)[1::2] if m["tokenler"][:2] and "teknisyeniniz" in m["tokenler"]]
    assert ovgu and all(set(m["etiketler"]) == {"O"} for m in ovgu)
