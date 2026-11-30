import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import gercek_etiketle as g  # noqa: E402


def test_temizle():
    assert g.temizle('@USER @USER sen ne salak adamsın yaaaaa URL 😍') == "sen ne salak adamsın yaa"
    assert g.temizle("#Dürüst yorum#hoş güzel!!!!") == "Dürüst yorum hoş güzel!"
    assert g.temizle('"Kombi kronik arızalı" devreye girerken') == "Kombi kronik arızalı devreye girerken"


def test_cumlelere_bol_eler():
    metin = "Kargom on gündür gelmedi. Bana 0532 123 45 67 numarasından dönün. Oslobet hesabım kapandı. Tamam."
    assert g.cumlelere_bol(metin) == ["Kargom on gündür gelmedi."]  # telefon, bahis ve kısa cümle elenir


def test_etiketle_kaldigi_yerden_devam(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "GERCEK", tmp_path)
    havuz = [{"id": f"gercek_x_{i:05d}", "kaynak": "x", "kaynak_id": str(i), "orijinal_etiket": "1.0",
              "metin": f"internetim {i} gündür çekmiyor"} for i in range(25)]
    (tmp_path / "havuz.jsonl").write_text("\n".join(json.dumps(h) for h in havuz), encoding="utf-8")
    istekler = []

    def sahte(sicaklik):
        def cagir(sistem, mesajlar, sema, model):
            n = mesajlar[-1]["content"].count("Müşteri:")
            istekler.append(n)
            return {"cumleler": [{"no": i, "flagler": [{"tur": "SIKAYET", "bas": 0, "bit": 3}]} for i in range(1, n + 1)]}
        return cagir

    monkeypatch.setattr(g, "openai_llm", sahte)
    cikti = tmp_path / "gercek.jsonl"
    g.etiketle(cikti, toplu=10, gunluk_istek=2, istek_arasi=0)   # 2 istek → 20 cümle, sonra durur
    assert istekler == [10, 10] and len(cikti.read_text().splitlines()) == 20
    g.etiketle(cikti, toplu=10, gunluk_istek=5, istek_arasi=0)   # kalan 5
    satirlar = [json.loads(l) for l in cikti.read_text().splitlines()]
    assert istekler == [10, 10, 5] and len({s["id"] for s in satirlar}) == 25
    assert satirlar[0]["siralar"][0]["flagler"][0]["metin"] == "internetim 0 gündür çekmiyor"


def test_hizmet_sikayetleri_once(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "GERCEK", tmp_path)
    metinler = ["Çanta çok küçük geldi beğenmedim hiç.", "Kargo on gündür teslim edilmedi kimse dönmüyor."]
    (tmp_path / "nanelimon.jsonl").write_text("\n".join(json.dumps(
        {"kaynak": "nanelimon", "id": str(i), "metin": m, "orijinal_etiket": "1.0"}) for i, m in enumerate(metinler)),
        encoding="utf-8")
    g.hazirla({"nanelimon_sikayet": 1}, tohum=0)
    secilen = [json.loads(l) for l in (tmp_path / "havuz.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["metin"] for x in secilen] == ["Kargo on gündür teslim edilmedi kimse dönmüyor."]


def test_havuz_filtreleri():
    assert g.cumlelere_bol("Tüketici Kanunu 31. madde açık. Kargom gelmedi hâlâ bekliyorum.") == [
        "Tüketici Kanunu 31. madde açık.", "Kargom gelmedi hâlâ bekliyorum."]
    assert g.cumlelere_bol("Sonu 0469 ile biten kartımdan aidat kesildi.") == []
    assert g.cumlelere_bol("5009 ile biten kartıma ücret yansıtıldı.") == []
    assert g.DISLA.search("Oynamak bir şans oyunudur ama oyuna giremiyorum")
    assert not g.DISLA.search("Kombi arızası için servis çağırdım")


def test_rapor(tmp_path, capsys):
    def satir(kaynak, metin, flagler):
        return json.dumps({"kaynak": kaynak, "siralar": [{"metin": metin, "flagler": flagler}]})
    yol = tmp_path / "g.jsonl"
    yol.write_text("\n".join([
        satir("offenseval_off", "sen ne salak adamsın", [{"tur": "KUFUR", "metin": "salak"}]),
        satir("offenseval_off", "bunlar hep böyle zaten", []),
        satir("offenseval_not", "köpekler havlıyor", []),
    ]), encoding="utf-8")
    g.rapor(yol)
    out = capsys.readouterr().out
    assert "offenseval_off" in out and "50%" in out and "bunlar hep böyle zaten" in out
