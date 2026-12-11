"""Flag motoru: kelime listeleri → BILOU etiketleri. src/tahmin.py'deki FlagModeli'ni sarar.

Model klasörü yoksa sistem yine çalışır, ama hiç flag üretmez ve model_surumu "yok" olarak kaydedilir
(arayüzde bu açıkça görünür; sahte sonuç üretilmez).
"""
from __future__ import annotations

import hashlib
import logging
import sys
from pathlib import Path
from typing import Protocol

from .ayarlar import KOK

log = logging.getLogger(__name__)
sys.path.insert(0, str(KOK / "src"))


class FlagMotoru(Protocol):
    surum: str

    def etiketle(self, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None) -> list[list[str]]: ...


def guvenli_etiketle(motor, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None
                     ) -> tuple[list[list[str]], list[list[float | None]]]:
    """(etiketler, kelime güvenleri). Güven: kelimenin seçilen türüne (B/I/L/U toplamı; O için O'ya) verilen
    olasılık, 0–1. Motor güven veremiyorsa (sahte/boş motor) güvenler None."""
    if hasattr(motor, "etiketle_guvenli"):
        return motor.etiketle_guvenli(cumleler, baglamlar)
    et = motor.etiketle(cumleler, baglamlar=baglamlar)
    return et, [[None] * len(x) for x in et]


class BosFlagMotoru:
    surum = "yok"

    def etiketle(self, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None) -> list[list[str]]:
        return [["O"] * len(c) for c in cumleler]


class ModelFlagMotoru:
    def __init__(self, klasor: str, onnx: str | None):
        from tahmin import model_ac  # src/tahmin.py

        parcalar = [Path(x) for x in klasor.split("+")]  # "a+b": iki modelin olasılık ortalaması (topluluk)
        if onnx and not all((k / onnx).exists() for k in parcalar):
            log.warning("%s yok, PyTorch ile çalışılacak (önce: python src/onnx_cevir.py ...)", onnx)
            onnx = None
        self.model = model_ac("+".join(str(k) for k in parcalar), onnx=onnx)
        ozetler = []
        for k in parcalar:
            agirlik = k / onnx if onnx else next(iter(sorted(k.glob("*.safetensors"))), k / "config.json")
            ozetler.append(hashlib.sha256(agirlik.read_bytes()).hexdigest()[:10])
        self.surum = f"{'+'.join(k.name for k in parcalar)}:{onnx or 'pytorch'}:{'+'.join(ozetler)}"

    def etiketle(self, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None) -> list[list[str]]:
        """baglamlar: her sıradan ÖNCEKİ sıranın kelimeleri (bağlamlı model kullanır; diğerleri yok sayar)."""
        if not self.model.baglam_kelime:
            return pencereli_etiketle(lambda c, b: self.model.etiketle(c), cumleler)
        from baglam import normal_kelimeler

        b = [normal_kelimeler(x, self.model.baglam_kelime) for x in (baglamlar or [[] for _ in cumleler])]
        # bağlam ~15 kelime yer kaplar: pencere daralır ki 128 alt-kelimeye sığsın
        return pencereli_etiketle(lambda c, bb: self.model.etiketle(c, baglamlar=bb), cumleler, b,
                                  pencere=PENCERE - 10, adim=ADIM - 5)

    def _guvenli(self, cumleler, baglamlar):
        """Bir pencere grubu: kelime olasılıkları → etiket (eşikler + toparla, etiketle ile aynı) + güven."""
        q = self.model.kelime_olasiliklari(cumleler, baglamlar if self.model.baglam_kelime else None)
        etiketler = self.model.coz(cumleler, q)
        id2 = self.model.modeller[0].id2etiket if hasattr(self.model, "modeller") else self.model.id2etiket
        tur_no: dict[str, list[int]] = {}
        for i, e in id2.items():
            tur_no.setdefault(e.split("-", 1)[-1], []).append(int(i))
        out = []
        for et, p in zip(etiketler, q):
            out.append([(e, round(float(p[j, tur_no[e.split("-", 1)[-1]]].sum()), 3)) for j, e in enumerate(et)])
        return out

    def etiketle_guvenli(self, cumleler, baglamlar=None):
        from baglam import normal_kelimeler

        if self.model.baglam_kelime:
            b = [normal_kelimeler(x, self.model.baglam_kelime) for x in (baglamlar or [[] for _ in cumleler])]
            sonuc = pencereli_etiketle(self._guvenli, cumleler, b, pencere=PENCERE - 10, adim=ADIM - 5)
        else:
            sonuc = pencereli_etiketle(lambda c, bb: self._guvenli(c, None), cumleler)
        return [[x[0] for x in s] for s in sonuc], [[x[1] for x in s] for s in sonuc]


PENCERE, ADIM = 40, 20  # kelime: model en çok 128 alt-kelime görür (~45–55 Türkçe kelime)


def pencereli_etiketle(etiketle, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None,
                       pencere: int = PENCERE, adim: int = ADIM, toplu: int = 32) -> list[list[str]]:
    """Uzun sıraları (Whisper bir sırayı 60–100 kelime yazabiliyor) örtüşen pencerelere böler; modelin 128
    alt-kelime sınırı yüzünden sonları kırpılıp hiç etiketlenmiyordu. Her kelimenin etiketi, onu pencerenin
    ortasına en yakın gördüğü pencereden alınır (iki yanında bağlam olan tahmin); sonra öbekler onarılır.
    etiketle(cumleler, baglamlar): ilk pencerenin bağlamı önceki sıra, sonrakilerinki aynı sıranın önceki kelimeleri."""
    from .isleme import bilou_onar

    parcalar: list[tuple[int, int, int]] = []  # (cümle, başlangıç, bitiş)
    for c, k in enumerate(cumleler):
        if len(k) <= pencere:
            parcalar.append((c, 0, len(k)))
            continue
        bas = 0
        while True:
            parcalar.append((c, bas, min(bas + pencere, len(k))))
            if bas + pencere >= len(k):
                break
            bas += adim
    def baglam(c: int, b: int) -> list[str]:
        if b > 0:
            return list(cumleler[c][max(0, b - 15): b])
        return list(baglamlar[c]) if baglamlar else []

    tahmin: list[list[str]] = []
    for i in range(0, len(parcalar), toplu):
        grup = parcalar[i: i + toplu]
        tahmin += etiketle([cumleler[c][b:e] for c, b, e in grup], [baglam(c, b) for c, b, _ in grup])
    bos = ("O", None) if tahmin and tahmin[0] and isinstance(tahmin[0][0], tuple) else "O"
    sonuc = [[bos] * len(k) for k in cumleler]
    uzaklik = [[float("inf")] * len(k) for k in cumleler]
    for (c, b, e), et in zip(parcalar, tahmin):
        orta = (b + e - 1) / 2
        for j, etiket in enumerate(et):
            u = abs(b + j - orta)
            if u < uzaklik[c][b + j]:
                uzaklik[c][b + j], sonuc[c][b + j] = u, etiket
    if bos != "O":  # (etiket, güven) çiftleri: onarım yalnız etiketlere
        return [list(zip(bilou_onar([x[0] for x in et]), [x[1] for x in et])) if len(k) > pencere else et
                for k, et in zip(cumleler, sonuc)]
    return [bilou_onar(et) if len(k) > pencere else et for k, et in zip(cumleler, sonuc)]


def flag_motoru_kur(klasor: str, onnx: str | None) -> FlagMotoru:
    if not all((Path(x) / "config.json").exists() for x in klasor.split("+")):
        log.warning("flag modeli bulunamadı (%s): flag üretilmeyecek", klasor)
        return BosFlagMotoru()
    return ModelFlagMotoru(klasor, onnx)
