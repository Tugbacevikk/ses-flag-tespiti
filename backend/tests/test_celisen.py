"""Çelişen tür kuralı: özel türün flag'i, aynı konuşma sırasında çelişen türden bir flag varsa konmaz
(Teşekkür + Şikâyet = alaycı teşekkür)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.listeler import Katman  # noqa: E402
from flagapi.stt import Kelime  # noqa: E402
from test_api import SR, SahteStt, bekle, istemci, ses_uret  # noqa: E402,F401


def test_katman_celiskiyi_kaldir():
    k = Katman(celisen={"TESEKKUR": {"SIKAYET"}})
    et = ["B-TESEKKUR", "L-TESEKKUR", "B-SIKAYET", "L-SIKAYET"]
    yeni, kalkan = k.celiskiyi_kaldir(et)
    assert yeni == ["O", "O", "B-SIKAYET", "L-SIKAYET"] and kalkan == [0, 1]
    assert k.celiskiyi_kaldir(["U-TESEKKUR", "O"]) == (["U-TESEKKUR", "O"], [])  # çelişen yok
    # görünmeyen (bu konuşmacıda aranmayan) çelişen flag sayılmaz
    assert k.celiskiyi_kaldir(et, lambda e: not e.endswith("SIKAYET"))[1] == []
    assert Katman().celiskiyi_kaldir(et) == (et, [])


class TesekkurStt(SahteStt):
    def yaz(self, ornekler):
        sn = round(len(ornekler) / SR)
        metin = {1: "teşekkür ederim üç gündür internetim çekmiyor", 3: "teşekkür ederim gerçekten"}.get(sn, "")
        kel = metin.split()
        adim = len(ornekler) / SR / max(1, len(kel))
        return [Kelime(k, i * adim, (i + 1) * adim) for i, k in enumerate(kel)]


def test_celisen_tur_analizde_ve_api(istemci):
    with istemci(stt=TesekkurStt()) as c:
        t = c.post("/api/flag-turleri", json={"ad": "Teşekkür", "celisen": ["SIKAYET"]}).json()
        assert t["celisen"] == ["SIKAYET"]
        assert c.post("/api/listeler", json={"tur": t["kod"], "ifade": "teşekkür ederim"}).status_code == 201
        assert c.patch(f"/api/flag-turleri/{t['kod']}", json={"celisen": ["YOK_BOYLE"]}).status_code == 422
        assert c.patch(f"/api/flag-turleri/{t['kod']}", json={"celisen": [t["kod"]]}).status_code == 422
        wav = ses_uret([(0, 0.5, 1.0), (0, 3.0, 3.0)])  # iki müşteri sırası
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = c.get(f"/api/calls/{r['cagri_id']}/flags").json()
        # alaycı sırada (şikâyetle birlikte) teşekkür yok; yalnız teşekkür eden sırada var
        assert sorted((f["tur"], f["metin"]) for f in flagler) == sorted(
            [("SIKAYET", "üç gündür internetim çekmiyor"), (t["kod"], "teşekkür ederim")])
        # ayar dosyasıyla taşınır
        disa = c.get("/api/ayarlar/disa-aktar").json()
        assert next(x for x in disa["turler"] if x["kod"] == t["kod"])["celisen"] == ["SIKAYET"]
        # kaldırılınca kural kalkar
        assert c.patch(f"/api/flag-turleri/{t['kod']}", json={"celisen": []}).json()["celisen"] == []
