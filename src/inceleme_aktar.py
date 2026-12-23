"""İnsanın arayüzde düzelttiği GERÇEK çağrıları eğitim/test verisine aktarır (kontrollü döngü).

    python src/inceleme_aktar.py                       # → data/bilou/gercek_incelenmis_egitim.jsonl + _test.jsonl
    python src/inceleme_aktar.py --test-orani 0.3 --db postgresql+psycopg://...

Hangi çağrılar alınır: analizi bitmiş, en az bir inceleme kararı olan ve modelin HER flag'ine karar verilmiş
(✓ / ✗ / Tür) çağrılar. Yarım incelenmiş çağrı alınmaz: incelenmemiş flag'in doğru mu yanlış mı olduğu bilinmez,
eğitime gürültü katar (--yarim ile yine de alınır). Kaçırılan flag'lerin "Flag / listeye ekle" ile işaretlendiği varsayılır.

Etiketler veritabanındaki SON hâldir: arayüzdeki her düzeltme (flag sil / tür değiştir / ekle / satır böl /
konuşmacı düzelt) saklı kelime etiketlerine işlenmiştir. Metin KVKK maskesinden geçmiştir ([NUMARA], [EPOSTA]).
Anons (SISTEM) satırları alınmaz; temsilci satırında yalnız KÜFÜR görünür etikettir (diğerleri O).

Eğitim / test ayrımı ÇAĞRI düzeyinde ve kalıcıdır (çağrı kimliğinin özeti): bir çağrının satırları iki tarafa
bölünmez, yeni çağrılar eklendikçe eski çağrı tarafını değiştirmez. Test tarafı gerçek altın test setidir: ona
bakarak model/eşik ayarlanırsa artık kör değildir (degerlendirme/README.md).

Çıktı biçimi donustur.py ile aynı ({id, konusmaci, tokenler, etiketler}); egit.py --ek-egitim / karsilastir.py --veri.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.path.insert(0, str(Path(__file__).parent))
from gercek_olc import FLAG_KARARLARI, cagri_say  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


def test_mi(cagri_id: str, oran: float) -> bool:
    """Kalıcı, çağrı düzeyinde ayrım: özetin ilk 8 hanesi [0, 1)'e."""
    return int(hashlib.sha256(cagri_id.encode()).hexdigest()[:8], 16) / 0x1_0000_0000 < oran


def satirlar(cagri, siralar, incelemeler=()) -> list[dict]:
    """İncelemeler saklı etiketlerin üstüne yeniden uygulanır (yeniden_flagle ile aynı yol): arayüzden gelenler
    zaten işlenmiştir (tekrar uygulamak bir şey değiştirmez), yalnız API'den (POST /api/reviews) gelen "yanlış"
    ve "tür" kararları da etikete yansısın diye."""
    from flagapi.duzeltme import _inceleme_islemi, duzeltme_uygula

    sira = [{"no": x.no, "konusmaci": x.konusmaci, "kanal": x.kanal, "kelimeler": x.kelimeler} for x in siralar]
    for i in sorted(incelemeler, key=lambda x: (x.zaman, x.id)):
        d = _inceleme_islemi(i)
        if d and d["sira_no"] < len(sira):
            try:
                duzeltme_uygula(sira[d.pop("sira_no")], **d)
            except ValueError:
                pass
    out = []
    for x in sira:
        if x["konusmaci"] == "SISTEM" or not x["kelimeler"]:
            continue
        et = [k.get("etiket", "O") for k in x["kelimeler"]]
        if x["konusmaci"] == "TEMSILCI":
            et = [e if e.endswith("KUFUR") else "O" for e in et]
        out.append({"id": f"gercek_{cagri.id[:12]}_{x['no']:03d}", "konusmaci": x["konusmaci"],
                    "tokenler": [k["metin"] for k in x["kelimeler"]], "etiketler": et})
    return out


def aktar(Oturum, test_orani: float = 0.2, yarim: bool = False) -> tuple[list[dict], list[dict], dict]:
    from sqlalchemy import select

    from flagapi.db import Cagri, Flag, Inceleme, Sira

    egitim, test, say = [], [], {"alinan": 0, "yarim": 0, "incelenmemis": 0}
    with Oturum() as s:
        for c in s.scalars(select(Cagri).where(Cagri.durum == "bitti").order_by(Cagri.olusturma)).all():
            inc = s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)).all()
            if not any(i.karar in FLAG_KARARLARI for i in inc):
                say["incelenmemis"] += 1
                continue
            _, incelenmedi = cagri_say(inc, s.scalars(select(Flag).where(Flag.cagri_id == c.id)).all())
            if incelenmedi and not yarim:
                say["yarim"] += 1
                continue
            sat = satirlar(c, s.scalars(select(Sira).where(Sira.cagri_id == c.id).order_by(Sira.no)).all(), inc)
            (test if test_mi(c.id, test_orani) else egitim).extend(sat)
            say["alinan"] += 1
    return egitim, test, say


def yaz(yol: Path, satirlar_: list[dict]) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("w", encoding="utf-8") as f:
        for x in satirlar_:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", help="varsayılan: backend ayarındaki veritabanı")
    ap.add_argument("--cikti", default=str(KOK / "data" / "bilou" / "gercek_incelenmis"))
    ap.add_argument("--test-orani", type=float, default=0.2)
    ap.add_argument("--yarim", action="store_true", help="her flag'ine karar verilmemiş çağrıları da al")
    a = ap.parse_args()

    from flagapi.ayarlar import Ayarlar
    from flagapi.db import baglan

    _, Oturum = baglan(a.db or Ayarlar().db_url)
    egitim, test, say = aktar(Oturum, a.test_orani, a.yarim)
    yaz(Path(a.cikti + "_egitim.jsonl"), egitim)
    yaz(Path(a.cikti + "_test.jsonl"), test)
    flagli = sum(any(e != "O" for e in x["etiketler"]) for x in egitim + test)
    print(f"{say['alinan']} çağrı alındı ({say['yarim']} yarım incelenmiş, {say['incelenmemis']} incelenmemiş atlandı)")
    print(f"eğitim {len(egitim)} · test {len(test)} satır · flag'li satır {flagli}")
    print(f"→ {a.cikti}_egitim.jsonl / _test.jsonl  (data/ git'e girmez; test tarafına bakıp ayar yapma)")


if __name__ == "__main__":
    main()
