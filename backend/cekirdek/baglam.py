"""Bağlamlı flag modeli: her sıra, bir ÖNCEKİ konuşma sırasıyla birlikte okunur.

"Yok, kalmadım" tek başına anlamsız; önünde "memnun kaldınız mı?" olunca şikâyet. Temsilcinin sorusu da tek başına
şikâyet sanılabiliyor; ardından gelen cevapla birlikte daha az. Model girdisi:
    [CLS] önceki sıranın son N kelimesi [SEP] bu sıranın kelimeleri [SEP]
Etiket yalnız ikinci parçanın kelimelerinde öğrenilir/tahmin edilir. Bağlam her zaman STT biçiminde (küçük harf,
noktalamasız): gerçek sistemde önceki sıra da STT'den gelir.

Eğitim: python src/egit.py ... --baglam 15        (model klasörüne baglam.json yazılır)
Tahmin: FlagModeli bağlamlı modeli tanır; etiketle(cumleler, baglamlar=[...]) — verilmezse bağlam boş.
"""
from __future__ import annotations

import json
from pathlib import Path

from .stt_bicimi import stt_bicimine_cevir

DOSYA = "baglam.json"


def sira_kimligi(satir_id: str) -> tuple[str, int] | None:
    """"dlg_00257_11" / "dlg_00257_11-stt" → ("dlg_00257", 11). Sıra numarası yoksa None."""
    temel = satir_id.removesuffix("-stt")
    if "_" not in temel:
        return None
    did, no = temel.rsplit("_", 1)
    return (did, int(no)) if no.isdigit() else None


def normal_kelimeler(tokenler: list[str], en_cok: int) -> list[str]:
    """Bağlam: STT biçimi (küçük harf, noktalamasız), son en_cok kelime."""
    tok, _ = stt_bicimine_cevir(list(tokenler), ["O"] * len(tokenler))
    return tok[-en_cok:] if en_cok else []


def baglam_ekle(satirlar: list[dict], en_cok: int, kaynak: list[dict] | None = None) -> None:
    """Her satıra "baglam" (önceki sıranın son en_cok kelimesi; yoksa []) ekler. kaynak: önceki sıraların
    aranacağı satırlar (verilmezse satirlar; "-stt" kopyaları asıl sırayla eşleşir)."""
    sozluk: dict[tuple[str, int], list[str]] = {}
    for s in kaynak if kaynak is not None else satirlar:
        k = sira_kimligi(s["id"])
        if k and not s["id"].endswith("-stt"):
            sozluk[k] = s["tokenler"]
    for s in satirlar:
        k = sira_kimligi(s["id"])
        onceki = sozluk.get((k[0], k[1] - 1)) if k else None
        s["baglam"] = normal_kelimeler(onceki, en_cok) if onceki else []


def baglam_ayari(klasor: str | Path) -> int:
    """Model bağlamlıysa önceki sıradan kaç kelime aldığı; değilse 0."""
    yol = Path(klasor) / DOSYA
    return int(json.loads(yol.read_text(encoding="utf-8-sig")).get("kelime", 0)) if yol.exists() else 0


def baglam_yaz(klasor: str | Path, en_cok: int) -> None:
    (Path(klasor) / DOSYA).write_text(json.dumps({"kelime": en_cok}), encoding="utf-8")


def kodla(tokenizer, cumleler: list[list[str]], baglamlar: list[list[str]] | None, max_uzunluk: int,
          padding: bool = False):
    """Tokenizer çıktısı + her örnek için "bu sıranın" kelime numaraları (bağlam parçası None).
    baglamlar None → tek parça (eski, bağlamsız modeller)."""
    if baglamlar is None:
        kod = tokenizer(cumleler, is_split_into_words=True, truncation=True, max_length=max_uzunluk,
                        padding=padding)
        return kod, [kod.word_ids(i) for i in range(len(cumleler))]
    kod = tokenizer([list(b) for b in baglamlar], cumleler, is_split_into_words=True, truncation="longest_first",
                    max_length=max_uzunluk, padding=padding)
    kelime = []
    for i in range(len(cumleler)):
        kelime.append([w if q == 1 else None for w, q in zip(kod.word_ids(i), kod.sequence_ids(i))])
    return kod, kelime
