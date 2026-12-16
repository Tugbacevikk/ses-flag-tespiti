"""firma_guncelle.py saf yardımcıları (model / veritabanı gerekmez)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from firma_guncelle import egitim_komutu, karar, rapor_yaz, veri_ozeti, yeterli_mi  # noqa: E402


def skor(f1: dict, gercek: dict, cumle=0.7, yanlis=3, kacan=4):
    return {"f1": {t: f1.get(t) for t in ("SIKAYET", "IPTAL", "KUFUR", "IADE")},
            "gercek": {t: gercek.get(t, 0) for t in ("SIKAYET", "IPTAL", "KUFUR", "IADE")},
            "cumle": cumle, "yanlis": yanlis, "kacan": kacan}


def test_veri_ozeti():
    s = [{"id": "gercek_a_001", "tokenler": ["iptal", "edin", "lütfen"], "etiketler": ["B-IPTAL", "L-IPTAL", "O"]},
         {"id": "gercek_a_002", "tokenler": ["rezalet"], "etiketler": ["U-SIKAYET"]},
         {"id": "gercek_b_001", "tokenler": ["merhaba"], "etiketler": ["O"]}]
    o = veri_ozeti(s)
    assert o["cagri"] == 2 and o["sira"] == 3 and o["flag"] == 2
    assert o["tur"]["IPTAL"] == 1 and o["tur"]["SIKAYET"] == 1 and o["tur"]["IADE"] == 0


def test_yeterli_mi():
    e = {"cagri": 25, "flag": 150}
    assert yeterli_mi(e, {"cagri": 6, "flag": 20}, 30, 100)[0]
    assert not yeterli_mi(e, {"cagri": 4, "flag": 20}, 30, 100)[0]  # toplam 29 çağrı
    assert not yeterli_mi({"cagri": 40, "flag": 50}, {"cagri": 6, "flag": 20}, 30, 100)[0]
    assert not yeterli_mi(e, {"cagri": 10, "flag": 0}, 30, 100)[0]


def test_karar_kabul_ve_ret():
    g = {"SIKAYET": 40, "IPTAL": 10, "KUFUR": 2, "IADE": 6}
    eski = skor({"SIKAYET": 0.70, "IPTAL": 0.80, "KUFUR": 1.0, "IADE": 0.75}, g)
    iyi = skor({"SIKAYET": 0.78, "IPTAL": 0.79, "KUFUR": 0.5, "IADE": 0.80}, g)  # KÜFÜR 2 örnek: sayılmaz
    assert karar(eski, iyi) == (True, [])
    kotu_tur = skor({"SIKAYET": 0.85, "IPTAL": 0.70, "KUFUR": 1.0, "IADE": 0.80}, g)  # ort. yükseldi, İPTAL −0,10
    ok, n = karar(eski, kotu_tur)
    assert not ok and any("IPTAL" in x for x in n)
    dusuk_ort = skor({"SIKAYET": 0.69, "IPTAL": 0.79, "KUFUR": 1.0, "IADE": 0.74}, g)
    ok, n = karar(eski, dusuk_ort)
    assert not ok and any("ortalama" in x for x in n)
    # genel testte gerileme reddedilir
    genel = {"SIKAYET": 95, "IPTAL": 40, "KUFUR": 12, "IADE": 17}
    ok, n = karar(eski, iyi, skor({"SIKAYET": 0.82, "IPTAL": 0.85, "KUFUR": 1.0, "IADE": 0.90}, genel),
                  skor({"SIKAYET": 0.81, "IPTAL": 0.78, "KUFUR": 1.0, "IADE": 0.90}, genel))
    assert not ok and n == ["genel test IPTAL: 0.85 → 0.78"]
    # yeterli örnekli tür yoksa karar verilmez
    assert not karar(skor({"KUFUR": 1.0}, {"KUFUR": 2}), skor({"KUFUR": 1.0}, {"KUFUR": 2}))[0]


def test_egitim_komutu():
    k = egitim_komutu("modeller/v6", "modeller/firma", "e.jsonl", "t.jsonl", "s.jsonl", 15, 3, 2e-5, 42)
    assert k[k.index("--model") + 1] == "modeller/v6" and k[k.index("--test-veri") + 1] == "t.jsonl"
    assert k[k.index("--ek-egitim") + 1] == "s.jsonl" and k[k.index("--baglam") + 1] == "15"
    k = egitim_komutu("m", "c", "e", "t", None, 0, 3, 2e-5, 42)
    assert "--ek-egitim" not in k and "--baglam" not in k


def test_rapor(tmp_path):
    g = {"SIKAYET": 40, "IPTAL": 10}
    s = skor({"SIKAYET": 0.7, "IPTAL": 0.8}, g)
    bilgi = {"tarih": "2026-12-16", "eski": "a+b", "yeni": "c+b", "egitim": {"cagri": 30, "flag": 200},
             "test": {"cagri": 8, "flag": 50}, "skor": {"eski": s, "yeni": s}, "kabul": True,
             "nedenler": ["firma testinde düşüş yok"], "ortam": "c+b", "eski_ortam": "a+b"}
    m = rapor_yaz(tmp_path / "r.md", bilgi)
    assert "KABUL" in m and "FLAG_MODEL_DIR=c+b" in m and "FLAG_MODEL_DIR=a+b" in m and "IADE" not in m


def test_esik_kopyala(tmp_path):
    import json

    from firma_guncelle import esik_kopyala

    a, b, c = tmp_path / "v6", tmp_path / "v4f", tmp_path / "firma"
    for k in (a, b, c):
        k.mkdir()
    (a / "toplu_esikler.json").write_text(json.dumps({"v6+v4f": {"IPTAL": 1.25}}), encoding="utf-8")
    assert esik_kopyala(f"{a}+{b}", f"{c}+{b}") == {"IPTAL": 1.25}
    assert json.loads((c / "toplu_esikler.json").read_text(encoding="utf-8")) == {"firma+v4f": {"IPTAL": 1.25}}
    (a / "esikler.json").write_text(json.dumps({"IADE": 0.5}), encoding="utf-8")
    assert esik_kopyala(str(a), str(c)) == {"IADE": 0.5}
    assert esik_kopyala(str(b), str(c)) == {}  # eşiksiz model → eşiksiz
