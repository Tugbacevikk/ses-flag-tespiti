"""Konuşma sırasının metnini düzeltme (K-041): kelime sayısı aynıysa kelimeler ve flag'ler güncellenir; değilse
düzeltme sıranın yanında saklanır; metin maskelenir; geri alınabilir."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import bekle, istemci, ses_uret  # noqa: E402,F401


def _cagri(c):
    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])
    r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
    assert bekle(c, r["is_id"])["durum"] == "bitti"
    return r["cagri_id"]


def test_ayni_kelime_sayisi_kelimeler_ve_flagler_guncellenir(istemci):
    with istemci() as c:
        cid = _cagri(c)
        t = c.get(f"/api/calls/{cid}/transcript").json()
        son = t["siralar"][-1]  # "üç gündür internetim çekmiyor" → ŞİKAYET
        assert " ".join(k["metin"] for k in son["kelimeler"]) == "üç gündür internetim çekmiyor"
        t2 = c.post(f"/api/calls/{cid}/metin", json={"sira_no": son["no"], "metin": "üç gündür internetim çekmiyo"}).json()
        s2 = next(x for x in t2["siralar"] if x["no"] == son["no"])
        assert [k["metin"] for k in s2["kelimeler"]][-1] == "çekmiyo"
        assert s2["duzeltme"]["stt"] == "üç gündür internetim çekmiyor" and s2["duzeltme"]["kelimeler_guncel"] is True
        assert any(d["karar"] == "metin_duzelt" for d in t2["duzeltmeler"])
        # kelimelerin zamanları ve etiketleri korunur
        assert [k["bas"] for k in s2["kelimeler"]] == [k["bas"] for k in son["kelimeler"]]
        # geri al: boş metin
        t3 = c.post(f"/api/calls/{cid}/metin", json={"sira_no": son["no"], "metin": ""}).json()
        s3 = next(x for x in t3["siralar"] if x["no"] == son["no"])
        assert "duzeltme" not in s3 and s3["kelimeler"][-1]["metin"] == "çekmiyor"


def test_farkli_kelime_sayisi_ve_maskeleme(istemci):
    with istemci() as c:
        cid = _cagri(c)
        son = c.get(f"/api/calls/{cid}/transcript").json()["siralar"][-1]
        t = c.post(f"/api/calls/{cid}/metin", json={
            "sira_no": son["no"], "metin": "üç gündür internetim çekmiyor numaram beş üç iki bir dört dokuz"}).json()
        s = next(x for x in t["siralar"] if x["no"] == son["no"])
        assert s["duzeltme"]["kelimeler_guncel"] is False and "[NUMARA]" in s["duzeltme"]["metin"]
        assert "dokuz" not in s["duzeltme"]["metin"]
        assert " ".join(k["metin"] for k in s["kelimeler"]) == "üç gündür internetim çekmiyor"  # kelimeler aynı kaldı
        assert c.post(f"/api/calls/{cid}/metin", json={"sira_no": 99, "metin": "x"}).status_code == 404
