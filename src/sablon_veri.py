"""Şablonla, LLM'siz, etiketi KESİN küçük veri: gerçek çağrıda kaçan üç kalıp için.

1. Memnuniyet / çözüm sorusuna olumsuz kısa cevap → ŞİKAYET ("memnun kaldınız mı?" → "yok, kalmadım").
   Olumlu cevap → flag yok (model her kısa cevabı şikâyet sanmasın).
2. Ürünü argo sıfatla kötüleme → ŞİKAYET, KÜFÜR değil ("öyle dandik bir yatak").
3. Daha önce şikâyet ettiğini söyleme → ŞİKAYET ("şikâyette bulundum").

Gemini bu kalıpları ya hiç etiketlemedi ya da halk ağzında bozuk Türkçe yazdı; şablon verisi az ama temiz.
Her örnek iki sıralık bir "diyalog": temsilci (bağlam) + müşteri; bağlamlı model önceki sırayı görür.

    python src/sablon_veri.py --cikti data/bilou/sablon.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import tokenize  # noqa: E402

MEMNUN_SORU = [
    "Servisten ve elemanlardan memnun kaldınız mı?", "Hizmetimizden memnun kaldınız mı?",
    "Teknisyenimizden memnun kaldınız mı?", "Ürünümüzden memnun musunuz?", "Kurulumdan memnun kaldınız mı?",
    "Aldığınız hizmetten memnun kaldınız mı?", "Anketimiz için soruyorum, memnun kaldınız mı?",
    "Gelen ekipten memnun kaldınız mı?",
]
MEMNUN_OLUMSUZ = [
    "yok kalmadım", "hiç memnun kalmadım", "memnun değilim", "hiç memnun değilim", "kalmadım", "hayır kalmadım",
    "maalesef memnun kalmadım", "pek memnun kalmadım", "yok yok kalmadım", "hiç de memnun değilim",
    "memnun kalmadım", "yok hiç memnun değilim",
]
COZUM_SORU = [
    "Sorununuz çözüldü mü?", "Arıza giderildi mi?", "Şikâyetiniz giderildi mi?", "Talebiniz sonuçlandı mı?",
    "Cihazınız şu an çalışıyor mu?",
]
COZUM_OLUMSUZ = [
    "çözülmedi", "hâlâ çözülmedi", "yok çözülmedi", "giderilmedi", "hayır hâlâ aynı", "olmadı", "hiç olmadı",
    "yok hâlâ bozuk", "sonuçlanmadı", "hâlâ çalışmıyor",
]
OLUMLU = [
    "evet memnun kaldım", "evet kaldım", "memnunum teşekkürler", "gayet memnunum", "evet çözüldü",
    "sağ olun çözüldü", "evet gayet iyiydi", "evet çalışıyor", "evet sorun kalmadı", "memnun kaldım sağ olun",
]
ONEK = ["", "vallahi", "valla", "hanımefendi", "kızım", "evladım", "bacım", "abi", "ya"]
SONEK = ["", "vallahi", "efendim", "kardeşim", "bacım"]

URUNLER = ["yatak", "ürün", "makine", "telefon", "koltuk", "cihaz", "kombi", "buzdolabı", "baza", "televizyon"]
SIFATLAR = ["dandik", "çürük", "iki paralık", "kalitesiz", "zırt pırt bozulan", "derme çatma", "berbat"]
KALIPLAR = ["öyle {s} bir {u}", "bu {u} çok {s}", "{u} {s} çıktı", "sizin {u} {s}", "aldığım {u} {s} çıktı",
            "{u} {r} öyle {s} bir {u}", "{u} {r} çok {s}"]
GENEL_BAGLAM = ["Anladım, dinliyorum.", "Evet efendim, buyurun.", "Nasıl yardımcı olabilirim?",
                "Peki, devam edin lütfen.", "Hangi ürünle ilgili?"]
SIKAYET_ETTIM = ["şikâyette bulundum", "şikâyet ettim", "tüketiciye şikâyet ettim", "kaç kere şikâyet ettim",
                 "şikâyet yazdım", "şikâyetlerde bulundum", "şikâyet ettim ama dönen olmadı", "şikâyete yazdım"]
SORUNLAR = ["yere yapışıyor", "iki günde bozuldu", "hep ses yapıyor", "çalışmıyor", "üstünde duramıyoruz",
            "bir haftada çöktü"]
SIKAYET_ONCE = ["ben telefonu açtım", "daha önce", "geçen hafta", "", "ben aradım"]


def satir(sid: str, konusmaci: str, onek: str, obek: str, sonek: str, tur: str | None) -> dict:
    """onek + öbek + sonek; yalnız öbek etiketlenir (tur None ise hepsi O)."""
    on = [t[0] for t in tokenize(onek)] if onek else []
    ob = [t[0] for t in tokenize(obek)]
    so = [t[0] for t in tokenize(sonek)] if sonek else []
    if tur is None:
        et = ["O"] * len(ob)
    elif len(ob) == 1:
        et = [f"U-{tur}"]
    else:
        et = [f"B-{tur}"] + [f"I-{tur}"] * (len(ob) - 2) + [f"L-{tur}"]
    return {"id": sid, "konusmaci": konusmaci, "tokenler": on + ob + so,
            "etiketler": ["O"] * len(on) + et + ["O"] * len(so), "kaynak": "sablon"}


def uret(adet: int, tohum: int) -> list[dict]:
    r = random.Random(tohum)
    out, n = [], 0

    def diyalog(soru: str, onek: str, obek: str, sonek: str, tur: str | None):
        nonlocal n
        did = f"sab_{n:05d}"
        n += 1
        out.append(satir(f"{did}_00", "TEMSILCI", "", soru, "", None))
        out.append(satir(f"{did}_01", "MUSTERI", onek, obek, sonek, tur))

    for _ in range(int(adet * 0.35)):  # olumsuz cevap → şikâyet
        if r.random() < 0.65:
            soru, cevap = r.choice(MEMNUN_SORU), r.choice(MEMNUN_OLUMSUZ)
        else:
            soru, cevap = r.choice(COZUM_SORU), r.choice(COZUM_OLUMSUZ)
        diyalog(soru, r.choice(ONEK), cevap, r.choice(SONEK), "SIKAYET")
    for _ in range(int(adet * 0.25)):  # olumlu cevap → flag yok
        diyalog(r.choice(MEMNUN_SORU + COZUM_SORU), r.choice(ONEK), r.choice(OLUMLU), r.choice(SONEK), None)
    for _ in range(int(adet * 0.25)):  # argo sıfatla kötüleme → şikâyet (küfür değil)
        u, s = r.choice(URUNLER), r.choice(SIFATLAR)
        diyalog(r.choice(GENEL_BAGLAM), r.choice(ONEK), r.choice(KALIPLAR).format(u=u, s=s, r=r.choice(SORUNLAR)),
                r.choice(SONEK), "SIKAYET")
    for _ in range(adet - int(adet * 0.35) - int(adet * 0.25) * 2):  # şikâyet ettim → şikâyet
        diyalog(r.choice(GENEL_BAGLAM), r.choice(SIKAYET_ONCE), r.choice(SIKAYET_ETTIM), r.choice(SONEK),
                "SIKAYET")
    for x in out:
        if r.random() < 0.6:
            x["tokenler"] = [t.replace("â", "a").replace("î", "i").replace("û", "u") for t in x["tokenler"]]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cikti", default="data/bilou/sablon.jsonl")
    ap.add_argument("--adet", type=int, default=600, help="diyalog (her biri temsilci + müşteri sırası)")
    ap.add_argument("--tohum", type=int, default=5)
    a = ap.parse_args()
    satirlar = uret(a.adet, a.tohum)
    with Path(a.cikti).open("w", encoding="utf-8") as f:
        for s in satirlar:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(f"{len(satirlar)} sıra ({a.adet} diyalog) → {a.cikti}")
    for s in satirlar[1:8:2]:
        print("  ", " ".join(f"{t}/{e}" if e != "O" else t for t, e in zip(s["tokenler"], s["etiketler"])))


if __name__ == "__main__":
    main()
