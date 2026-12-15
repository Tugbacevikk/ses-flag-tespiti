"""Anlamdan bul (K-031): tanımı yazılmış özel flag türlerini, kelime listesinde olmayan söyleyişlerde de bulur.

Hazır karar modeli GLiNER2.5-Decide-TR (Apache-2.0, ~0,3B, işlemcide cümle başına ~0,2 sn) her cümleye "bu cümlede
şunlardan hangileri var?" diye sorar; seçenekler türlerin Türkçe tanımları + "hiçbiri". Doğrulama setinde (K-031)
ana dört türde bizim modelden belirgin kötü olduğu için YALNIZ özel türlerde kullanılır; bulduğu flag'in kaynağı
"anlam" olur (model / liste / sözlükten ayrı).

İsteğe bağlıdır: ANLAM_MODELI boşsa ya da gliner2 kurulu değilse kapalıdır ve sistem eskisi gibi çalışır.
Model yerelde çalışır; çağrı metni dışarı gitmez (internet yalnız modeli ilk kez indirmek için; klasör yolu da olur).
"""
from __future__ import annotations

import logging
import threading

log = logging.getLogger(__name__)

HICBIRI = "Bunların hiçbiri yok: sıradan bir soru, bilgi verme, onay ya da teşekkür"
SORU = "Bu cümlede hangileri var?"


def bilou_araligi(etiketler: list[str]) -> tuple[int, int] | None:
    """Anlam flag'inin konacağı yer: cümle tamamen etiketsizse tamamı, değilse en uzun etiketsiz ardışık bölüm
    (en az 2 kelime; diğer türlerin flag'i bozulmaz). Uygun yer yoksa None."""
    if not etiketler:
        return None
    en_iyi, bas = None, None
    for i, e in enumerate(etiketler + ["X"]):
        if e == "O":
            bas = i if bas is None else bas
            continue
        if bas is not None:
            if en_iyi is None or i - bas > en_iyi[1] - en_iyi[0] + 1:
                en_iyi = (bas, i - 1)
            bas = None
    if en_iyi is None:
        return None
    if en_iyi != (0, len(etiketler) - 1) and en_iyi[1] - en_iyi[0] < 1:
        return None
    return en_iyi


def olasiliklar(sonuc: dict, gorev: str = "tur") -> dict[str, float]:
    """GLiNER çıktısı → etiket: olasılık ([{"label","confidence"}], ["A"], {"label",...} ya da (ad, olasılık))."""
    deger = sonuc.get(gorev, []) if isinstance(sonuc, dict) else sonuc
    if isinstance(deger, (str, dict)) or (isinstance(deger, tuple) and len(deger) == 2 and isinstance(deger[0], str)):
        deger = [deger]
    out: dict[str, float] = {}
    for x in deger or []:
        if isinstance(x, dict) and "label" in x:
            out[x["label"]] = float(x.get("confidence", x.get("score", 1.0)))
        elif isinstance(x, (tuple, list)) and len(x) == 2:
            out[str(x[0])] = float(x[1])
        elif isinstance(x, str):
            out[x] = 1.0
    return out


class AnlamBulucu:
    """Tembel yüklenir (ilk kullanımda); yüklenemezse bir kez uyarır ve kapalı kalır."""

    def __init__(self, model: str | None, esik: float = 0.7, toplu: int = 8):
        self.model_adi, self.esik, self.toplu = (model or "").strip(), esik, toplu
        self._model = None
        self._hata = False
        self._kilit = threading.Lock()

    @property
    def acik(self) -> bool:
        return bool(self.model_adi) and not self._hata

    def _yukle(self):
        with self._kilit:
            if self._model is None and not self._hata:
                try:
                    from gliner2 import AutoExtractor

                    self._model = AutoExtractor.from_pretrained(self.model_adi, map_location="cpu")
                    log.info("anlamdan bul açık: %s (eşik %.2f)", self.model_adi, self.esik)
                except Exception:  # noqa: BLE001 — paket ya da model yoksa sistem anlamsız devam eder
                    self._hata = True
                    log.exception("anlam modeli yüklenemedi (%s); anlamdan bul kapalı. Kurulum: "
                                  "pip install -r backend/requirements-anlam.txt", self.model_adi)
            return self._model

    def bul(self, cumleler: list[str], tanimlar: dict[str, str]) -> list[dict[str, float]]:
        """Her cümle için tür → olasılık (yalnız eşiği geçenler). tanimlar: tür kodu → Türkçe tanım."""
        if not cumleler or not tanimlar or not self.acik:
            return [{} for _ in cumleler]
        model = self._yukle()
        if model is None:
            return [{} for _ in cumleler]
        etiketler = {**tanimlar, "HICBIRI": HICBIRI}
        sema = model.create_schema().classification("tur", etiketler, multi_label=True, cls_threshold=0.0,
                                                     prompt=SORU)
        if len(cumleler) > 1 and hasattr(model, "batch_extract"):
            ham = model.batch_extract(cumleler, sema, batch_size=self.toplu, include_confidence=True)
        else:
            ham = [model.extract(c, sema, include_confidence=True) for c in cumleler]
        out = []
        for h in ham:
            o = olasiliklar(h)
            out.append({t: round(p, 3) for t, p in o.items() if t in tanimlar and p >= self.esik})
        return out
