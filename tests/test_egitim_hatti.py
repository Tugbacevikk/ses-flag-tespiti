"""Eğitim → ONNX → tahmin → hız testi hattının uçtan uca çalıştığını kontrol eder.

Gerçek BERTurk'ü indirmez: küçücük, rastgele ağırlıklı bir BERT'i yerelde kurar. Amaç skor değil,
scriptlerin birbirine doğru bağlandığını görmek. torch/transformers kurulu değilse atlanır.
"""
from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")
pytest.importorskip("onnxruntime")
pytest.importorskip("seqeval")

KOK = Path(__file__).parent.parent
SRC = KOK / "src"

SABLONLAR = [
    ("MUSTERI", "üç/B-SIKAYET gündür/I-SIKAYET internetim/I-SIKAYET çekmiyor/L-SIKAYET artık"),
    ("MUSTERI", "aboneliğimi/B-IPTAL iptal/I-IPTAL edin/L-IPTAL lütfen"),
    ("MUSTERI", "siz/O ne/O beceriksizsiniz/U-KUFUR ya"),
    ("MUSTERI", "faturam ne zaman gelir ?"),
    ("TEMSILCI", "iyi günler size nasıl yardımcı olabilirim ?"),
]


def _veri(yol: Path, diyalog_sayisi: int = 40) -> None:
    rng = random.Random(0)
    with yol.open("w", encoding="utf-8") as f:
        for d in range(diyalog_sayisi):
            for n, (k, m) in enumerate(rng.sample(SABLONLAR, 4)):
                p = [x.split("/") for x in m.split()]
                f.write(json.dumps({"id": f"dlg_{d:05d}_{n:02d}", "konusmaci": k,
                                    "tokenler": [x[0] for x in p], "etiketler": [x[1] if len(x) > 1 else "O" for x in p]},
                                   ensure_ascii=False) + "\n")


def _minik_bert(klasor: Path, veri: Path) -> None:
    from transformers import BertConfig, BertForMaskedLM, BertTokenizerFast

    kelimeler = sorted({t for l in veri.open(encoding="utf-8") for t in json.loads(l)["tokenler"]})
    klasor.mkdir(parents=True)
    (klasor / "vocab.txt").write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", *kelimeler]), encoding="utf-8")
    tok = BertTokenizerFast(vocab_file=str(klasor / "vocab.txt"), do_lower_case=False)
    tok.save_pretrained(klasor)
    cfg = BertConfig(vocab_size=len(tok), hidden_size=32, num_hidden_layers=2, num_attention_heads=2,
                     intermediate_size=64, max_position_embeddings=128)
    BertForMaskedLM(cfg).save_pretrained(klasor)


def _calistir(*args: str) -> str:
    r = subprocess.run([sys.executable, *args], cwd=KOK, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    return r.stdout


def test_uctan_uca(tmp_path: Path) -> None:
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    model = tmp_path / "model"

    # iki dosya birlikte (ör. gerçek cümleler + diyaloglar)
    ikinci = tmp_path / "ek.jsonl"
    ikinci.write_text("\n".join(l.replace('"dlg_', '"ek_') for l in veri.read_text(encoding="utf-8").splitlines()), encoding="utf-8")
    _calistir(str(SRC / "egit.py"), "--veri", str(veri), str(ikinci), "--model", str(temel), "--cikti", str(model),
              "--epok", "3", "--batch", "8", "--ogrenme-orani", "1e-3")
    metrik = json.loads((model / "metrikler.json").read_text(encoding="utf-8"))
    assert "test" in metrik and "micro avg" in metrik["test"]
    assert json.loads((model / "bolum.json").read_text(encoding="utf-8"))

    cikti = _calistir(str(SRC / "onnx_cevir.py"), str(model))
    assert (model / "model.onnx").exists() and (model / "model-int8.onnx").exists()
    assert "fp32 ONNX PyTorch ile uyuşmuyor" not in cikti

    sys.path.insert(0, str(SRC))
    from tahmin import FlagModeli

    for onnx in (None, "model.onnx", "model-int8.onnx"):
        m = FlagModeli(str(model), onnx=onnx)
        et = m.etiketle([["aboneliğimi", "iptal", "edin"], ["faturam", "ne", "zaman", "gelir", "?"]])
        assert [len(x) for x in et] == [3, 5]
        assert isinstance(m.flagler("Aboneliğimi iptal edin lütfen."), list)

    _calistir(str(SRC / "hiz_testi.py"), str(model), "--veri", str(veri), "--tekrar", "20")
    hiz = json.loads((model / "hiz.json").read_text(encoding="utf-8"))
    assert set(hiz) == {"pytorch", "onnx-fp32", "onnx-int8"} and all("f1" in v for v in hiz.values())


def test_damitma(tmp_path: Path) -> None:
    """Öğretmen model etiketsiz metni etiketler → yalnız eğitime eklenir; etiket verisindeki cümleler alınmaz."""
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    ogretmen = tmp_path / "ogretmen"
    _calistir(str(SRC / "egit.py"), "--veri", str(veri), "--model", str(temel), "--cikti", str(ogretmen),
              "--epok", "3", "--batch", "8", "--ogrenme-orani", "1e-3")
    derlem = tmp_path / "derlem.txt"
    altin = "aboneliğimi iptal edin lütfen"  # etiket verisinde var → damıtmaya girmemeli
    derlem.write_text("\n".join([altin, "faturam yine yanlış geldi rezalet", "kargom gelmedi kimse dönmedi",
                                 "bugün hava çok güzel", "yarın toplantı saat üçte"] * 4), encoding="utf-8")
    dmt = tmp_path / "damitma.jsonl"
    cikti = _calistir(str(SRC / "damit.py"), "--ogretmen", str(ogretmen), "--onnx", "", "--veri", str(veri),
                      "--derlem", str(derlem), "--kalipli", "10", "--rastgele", "10", "--guven", "0", "--cikti", str(dmt))
    assert "bitti" in cikti
    satirlar = [json.loads(l) for l in dmt.read_text(encoding="utf-8").splitlines()]
    assert satirlar and all(len(s["tokenler"]) == len(s["etiketler"]) for s in satirlar)
    assert not any(" ".join(s["tokenler"]) == altin for s in satirlar)
    ogrenci = tmp_path / "ogrenci"
    c = _calistir(str(SRC / "egit.py"), "--veri", str(veri), "--ek-egitim", str(dmt), "--model", str(temel),
                  "--cikti", str(ogrenci), "--epok", "1", "--batch", "8")
    assert "yalnız eğitime eklendi" in c and (ogrenci / "metrikler.json").exists()


def test_rol_modeli_egitimi(tmp_path: Path) -> None:
    """Diyaloglardan rol modeli: eğitim → ONNX → RolModeli tahmini (küçük model, yalnız hattın çalıştığını dener)."""
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    ham = tmp_path / "diyaloglar.jsonl"
    with ham.open("w", encoding="utf-8") as f:
        for i in range(30):
            f.write(json.dumps({"id": f"dlg_{i:05d}", "siralar": [
                {"konusmaci": "TEMSILCI", "metin": "İyi günler, size nasıl yardımcı olabilirim?"},
                {"konusmaci": "MUSTERI", "metin": "Faturam yine fazla geldi, aboneliğimi iptal edin."},
                {"konusmaci": "TEMSILCI", "metin": "Kaydınızı aldım, iyi günler dilerim."}]}, ensure_ascii=False) + "\n")
    cikti = tmp_path / "rol"
    c = _calistir(str(SRC / "rol_egit.py"), "--veri", str(ham), "--model", str(temel), "--cikti", str(cikti),
                  "--epok", "1", "--anons", "50", "--batch", "16")
    assert "doğruluk" in c and (cikti / "model-int8.onnx").exists()
    sys.path.insert(0, str(SRC))
    from rol_modeli import ROLLER, RolModeli

    for onnx in ("model-int8.onnx", None):
        t = RolModeli(str(cikti), onnx=onnx).tahmin(["nasıl yardımcı olabilirim", "faturam fazla geldi"])
        assert len(t) == 2 and all(r in ROLLER and 0 <= p <= 1 for r, p in t)


def test_konusmaci_metin_egitimi(tmp_path: Path) -> None:
    """Metinden konuşmacı: art arda sıralar → kelime başına rol; eğitim → ONNX → kayan pencereli tahmin."""
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    ham = tmp_path / "diyaloglar.jsonl"
    with ham.open("w", encoding="utf-8") as f:
        for i in range(30):
            f.write(json.dumps({"id": f"dlg_{i:05d}", "siralar": [
                {"konusmaci": "TEMSILCI", "metin": "İyi günler, size nasıl yardımcı olabilirim?"},
                {"konusmaci": "MUSTERI", "metin": "Faturam yine fazla geldi, aboneliğimi iptal edin."},
                {"konusmaci": "TEMSILCI", "metin": "Kaydınızı aldım."},
                {"konusmaci": "MUSTERI", "metin": "Tamam teşekkürler."},
                # uzun sıra: pencere modelin okuyabildiği uzunluğu (128) aşmasın (gerçek çalıştırmada çöktü)
                {"konusmaci": "MUSTERI", "metin": "faturam yine çok fazla geldi ve kimse geri dönmedi " * 15}]},
                ensure_ascii=False) + "\n")
    cikti = tmp_path / "km"
    c = _calistir(str(SRC / "konusmaci_metin_egit.py"), "--veri", str(ham), "--model", str(temel),
                  "--cikti", str(cikti), "--epok", "1", "--batch", "8")
    assert "kelime doğruluğu" in c and "konuşmacı değişimi" in c and (cikti / "model-int8.onnx").exists()
    sys.path.insert(0, str(SRC))
    from konusmaci_metin import KonusmaciMetinModeli

    kel = ("iyi günler size nasıl yardımcı olabilirim faturam yine fazla geldi " * 12).split()
    for onnx in ("model-int8.onnx", None):
        p = KonusmaciMetinModeli(str(cikti), onnx=onnx, pencere=40, adim=20).olasiliklar(kel)
        assert p.shape == (len(kel), 3) and abs(p.sum(1) - 1).max() < 1e-4


def test_esik_ayarla_ve_topluluk(tmp_path: Path) -> None:
    """Tür eşikleri doğrulamada seçilir, esikler.json'a yazılır, karşılaştırma ve iki modelin ortalaması çalışır."""
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    m = tmp_path / "m"
    _calistir(str(SRC / "egit.py"), "--veri", str(veri), "--model", str(temel), "--cikti", str(m),
              "--epok", "2", "--batch", "8", "--ogrenme-orani", "1e-3")
    c = _calistir(str(SRC / "esik_ayarla.py"), str(m), "--veri", str(veri), "--onnx", "")
    assert "seçilen eşikler" in c and (m / "esikler.json").exists()
    t = _calistir(str(SRC / "karsilastir.py"), str(m), f"{m}+{m}", "--veri", str(veri), "--onnx", "")
    assert "m*" in t and "m+m" in t
    t2 = _calistir(str(SRC / "karsilastir.py"), str(m), "--veri", str(veri), "--onnx", "", "--esiksiz")
    assert "*" not in t2.split("cümlesi")[-1].splitlines()[1]
    sys.path.insert(0, str(SRC))
    from tahmin import FlagModeli

    f = FlagModeli(str(m))
    assert set(f.esikler) == {"SIKAYET", "IPTAL", "KUFUR", "IADE"}
    cumle = [["faturam", "yine", "fazla", "geldi"]]
    assert f.coz(cumle, f.kelime_olasiliklari(cumle), {}) == FlagModeli(str(m), esikler={}).etiketle(cumle)


def test_baglamli_model(tmp_path: Path) -> None:
    """--baglam: önceki sıra da okunur; ONNX'te de çalışır; karsilastir bağlamı verir; arka uç motoru da."""
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    model = tmp_path / "model"
    _calistir(str(SRC / "egit.py"), "--veri", str(veri), "--model", str(temel), "--cikti", str(model),
              "--epok", "2", "--batch", "8", "--ogrenme-orani", "1e-3", "--baglam", "15")
    assert json.loads((model / "baglam.json").read_text(encoding="utf-8")) == {"kelime": 15}
    _calistir(str(SRC / "onnx_cevir.py"), str(model))

    sys.path.insert(0, str(SRC))
    from baglam import baglam_ekle, sira_kimligi
    from tahmin import FlagModeli

    assert sira_kimligi("dlg_00003_07-stt") == ("dlg_00003", 7) and sira_kimligi("tekil") is None
    satirlar = [{"id": "d_1_00", "tokenler": ["Memnun", "kaldınız", "mı", "?"]}, {"id": "d_1_01", "tokenler": ["yok"]},
                {"id": "d_1_01-stt", "tokenler": ["yok"]}]
    baglam_ekle(satirlar, 15)
    assert satirlar[0]["baglam"] == [] and satirlar[1]["baglam"] == ["memnun", "kaldınız", "mı"]
    assert satirlar[2]["baglam"] == ["memnun", "kaldınız", "mı"]

    for onnx in (None, "model-int8.onnx"):
        m = FlagModeli(str(model), onnx=onnx)
        assert m.baglam_kelime == 15
        et = m.etiketle([["aboneliğimi", "iptal", "edin"], ["faturam"]], baglamlar=[["iyi", "günler"], []])
        assert [len(x) for x in et] == [3, 1]
        assert isinstance(m.flagler("iptal edin", onceki="size nasıl yardımcı olabilirim"), list)

    cikti = _calistir(str(SRC / "karsilastir.py"), str(model), "--veri", str(veri), "--onnx", "", "--esiksiz")
    assert "esnek F1" in cikti

    sys.path.insert(0, str(KOK / "backend"))
    from flagapi.flag import ModelFlagMotoru

    motor = ModelFlagMotoru(str(model), "model-int8.onnx")
    uzun = ["aboneliğimi", "iptal", "edin"] * 20
    et = motor.etiketle([["iyi", "günler"], uzun], baglamlar=[[], ["iyi", "günler"]])
    assert [len(x) for x in et] == [2, 60]


def test_baglamli_topluluk_ve_arka_uc(tmp_path: Path) -> None:
    veri = tmp_path / "veri.jsonl"
    _veri(veri)
    temel = tmp_path / "minik-bert"
    _minik_bert(temel, veri)
    a, b = tmp_path / "a", tmp_path / "b"
    for m, tohum in ((a, "1"), (b, "2")):
        _calistir(str(SRC / "egit.py"), "--veri", str(veri), "--model", str(temel), "--cikti", str(m),
                  "--epok", "1", "--batch", "8", "--ogrenme-orani", "1e-3", "--baglam", "15", "--tohum", tohum)
    sys.path.insert(0, str(SRC))
    sys.path.insert(0, str(KOK / "backend"))
    from flagapi.flag import flag_motoru_kur
    from tahmin import model_ac

    t = model_ac(f"{a}+{b}")
    assert t.baglam_kelime == 15 and isinstance(t.flagler("iptal edin", onceki="buyurun"), list)
    motor = flag_motoru_kur(f"{a}+{b}", None)
    assert motor.surum.startswith("a+b:pytorch:")
    assert [len(x) for x in motor.etiketle([["iyi"], ["iptal", "edin"]], baglamlar=[[], ["iyi"]])] == [1, 2]
