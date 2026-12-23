"""Hangi konuşmacının sözünde hangi flag türü aranır ve bir sıranın görünen flag'leri."""
from __future__ import annotations

from cekirdek.bilou import bilou_to_spans

# Hangi sözde hangi flag aranır:
#  - SISTEM (IVR anonsu): hiçbiri (STT anonsu bozunca sahte küfür çıkıyordu).
#  - TEMSİLCİ: yalnız KÜFÜR (stereo ya da mono). "İptal talebinizi aldım", anket sorusu "memnun kaldınız mı"
#    flag değildir; temsilcinin küfrü önemlidir. (08.12: Whisper'la roller ve metin iyileşince mono'da da; önce
#    mono'da hepsi aranıyordu ve anket soruları şikâyet çıkıyordu.) Ayırma bir müşteri sırasını temsilci sanırsa
#    modelin bulduğu flag'ler kaybolmaz: "model_etiket"te saklanır, arayüzde rol Müşteri yapılınca geri gelir.
#  - MÜŞTERİ / bilinmiyor: hepsi.
# Flag'in kimden geldiği "konusmaci" alanında; arayüz temsilci flag'ini ayrıca gösterir.
FLAGSIZ_ROLLER = ("SISTEM",)
YERLESIK_TURLER = {"SIKAYET", "IPTAL", "KUFUR", "IADE"}


def aranan_turler(konusmaci: str, kanal: int | None, ozel: dict[str, str] | None = None) -> set[str] | None:
    """Bu sözde görünür olacak flag türleri; None = hepsi. ozel: arayüzden tanımlanan özel türler → kimde
    (MUSTERI | TEMSILCI | HEPSI; flagapi/listeler.py)."""
    ozel = ozel or {}
    if konusmaci in FLAGSIZ_ROLLER:
        return set()
    if konusmaci == "TEMSILCI":
        return {"KUFUR"} | {t for t, kim in ozel.items() if kim in ("TEMSILCI", "HEPSI")}
    if any(kim == "TEMSILCI" for kim in ozel.values()):  # yalnız temsilcide aranan özel tür müşteride görünmez
        return YERLESIK_TURLER | {t for t, kim in ozel.items() if kim != "TEMSILCI"}
    return None


def _gorunur(etiket: str, turler: set[str] | None) -> bool:
    return etiket != "O" and (turler is None or etiket.split("-", 1)[-1] in turler)


def sira_flaglari(no: int, konusmaci: str, kelimeler: list[dict], kanal: int | None = None,
                  onceki: list[dict] | None = None) -> list[dict]:
    """Bir sıranın (görünür) kelime etiketlerinden (BILOU) flag kayıtları. onceki: bir önceki sıranın kelimeleri
    (alt kategori için bağlam)."""
    from .altkategori import alt_kategori
    if aranan_turler(konusmaci, kanal) == set() or not kelimeler:
        return []
    out = []
    for sp in bilou_to_spans([k["metin"] for k in kelimeler], [k.get("etiket", "O") for k in kelimeler]):
        f = {"sira_no": no, "tur": sp["tur"], "metin": sp["metin"], "kelime_bas": sp["bas"], "kelime_bit": sp["bit"],
             "bas": kelimeler[sp["bas"]]["bas"], "bit": kelimeler[sp["bit"]]["bit"], "konusmaci": konusmaci}
        araliktaki = [kelimeler[i] for i in range(sp["bas"], sp["bit"] + 1)]
        if any(k.get("kaynak") == "anlam" for k in araliktaki):
            f["model_surumu"] = "anlam"  # tanımdan, anlamdan bulundu (flagapi/anlam.py, K-031)
        elif any(k.get("kaynak") == "liste" for k in araliktaki):
            f["model_surumu"] = "liste"  # arayüzdeki kelime listesi buldu (flagapi/listeler.py)
        f["alt_kategori"] = alt_kategori(sp["tur"], [k["metin"] for k in araliktaki], [k["metin"] for k in kelimeler],
                                         [k["metin"] for k in (onceki or [])])
        g = [k.get("guven") for k in araliktaki]
        f["guven"] = round(sum(g) / len(g), 3) if g and all(x is not None for x in g) else None
        out.append(f)
    return out

