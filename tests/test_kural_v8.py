import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kural_v8_duzelt import duzelt  # noqa: E402


def _et(metin: str, bas: int = 0, bit: int | None = None) -> dict:
    k = metin.split()
    bit = len(k) - 1 if bit is None else bit
    et = ["O"] * len(k)
    if bas == bit:
        et[bas] = "U-SIKAYET"
    else:
        et[bas], et[bit] = "B-SIKAYET", "L-SIKAYET"
        for i in range(bas + 1, bit):
            et[i] = "I-SIKAYET"
    return {"tokenler": k, "etiketler": et}


def test_isim_obegi_ayrilir():
    s, n = duzelt(_et("iade talebime hala dönüş yapılmadı"))
    assert s["etiketler"] == ["B-IADE", "L-IADE", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"] and n
    s, _ = duzelt(_et("geçen seferki iadem hala yatmadı"))
    assert s["etiketler"] == ["B-IADE", "I-IADE", "L-IADE", "B-SIKAYET", "L-SIKAYET"]
    s, _ = duzelt(_et("bakın iptal başvurum aylardır bekliyor", 1))
    assert s["etiketler"] == ["O", "B-IPTAL", "L-IPTAL", "B-SIKAYET", "L-SIKAYET"]


def test_fiilde_talep_tamami():
    assert duzelt(_et("param hala iade edilmedi"))[0]["etiketler"] == ["B-IADE", "I-IADE", "I-IADE", "L-IADE"]
    assert set(duzelt(_et("neden hala iptal etmediniz"))[0]["etiketler"]) == {"B-IPTAL", "I-IPTAL", "L-IPTAL"}
    s, _ = duzelt(_et("hattımı kapatmadınız ve hala fatura geliyor"))
    assert all(e.endswith("IPTAL") for e in s["etiketler"])
    s, _ = duzelt(_et("fazla ücreti geri ödemediniz"))
    assert all(e.endswith("IADE") for e in s["etiketler"])


def test_dokunulmayanlar():
    for m in ("modem sürekli kapanıyor", "internet hala yok", "iade politikanız berbat", "iptal ücreti çok yüksek"):
        s, _ = duzelt(_et(m))
        assert all(e.endswith("SIKAYET") for e in s["etiketler"]), m
    s = {"tokenler": ["iptal", "edin"], "etiketler": ["B-IPTAL", "L-IPTAL"]}
    assert duzelt(s)[0] is s
