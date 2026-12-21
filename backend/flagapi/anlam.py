"""Anlamdan bul (K-031): tanımı yazılmış özel flag türlerini, kelime listesinde olmayan söyleyişlerde de bulur.

Hazır karar modeli GLiNER2.5-Decide-TR (Apache-2.0, ~0,3B, işlemcide cümle başına ~0,2 sn) her cümleye "bu cümlede
şunlardan hangileri var?" diye sorar; seçenekler türlerin Türkçe tanımları + "hiçbiri". Doğrulama setinde (K-031)
ana dört türde bizim modelden belirgin kötü olduğu için YALNIZ özel türlerde kullanılır; bulduğu flag'in kaynağı
"anlam" olur (model / liste / sözlükten ayrı).

İsteğe bağlıdır: ANLAM_MODELI boşsa ya da gliner2 kurulu değilse kapalıdır ve sistem eskisi gibi çalışır.
Model yerelde çalışır; çağrı metni dışarı gitmez (internet yalnız modeli ilk kez indirmek için; klasör yolu da olur).
"""
from __future__ import annotations

import json
import logging
import math
import threading
from pathlib import Path

log = logging.getLogger(__name__)

HICBIRI = "Bunların hiçbiri yok: sıradan bir soru, bilgi verme, onay ya da teşekkür"
SORU = "Bu cümlede hangileri var?"


def bilou_araligi(etiketler: list[str], odak: list[int] | None = None) -> tuple[int, int] | None:
    """Anlam flag'inin konacağı yer (diğer türlerin flag'i bozulmaz): cümle tamamen etiketsizse tamamı; değilse
    etiketsiz ardışık bölümlerden (en az 2 kelime) odak kelimeyi (ipucu) içeren, yoksa ona en yakın, odak yoksa en
    uzun olan. Böylece flag'in metni ipucunu içerir ve listede okununca anlaşılır. Uygun yer yoksa None."""
    if not etiketler:
        return None
    bolumler, bas = [], None
    for i, e in enumerate(etiketler + ["X"]):
        if e == "O":
            bas = i if bas is None else bas
        elif bas is not None:
            bolumler.append((bas, i - 1))
            bas = None
    if bolumler == [(0, len(etiketler) - 1)]:
        return bolumler[0]
    bolumler = [b for b in bolumler if b[1] > b[0]]
    if not bolumler:
        return None
    if odak:
        def uzaklik(b):
            return min(0 if b[0] <= o <= b[1] else min(abs(o - b[0]), abs(o - b[1])) for o in odak)
        return min(bolumler, key=lambda b: (uzaklik(b), -(b[1] - b[0])))
    return max(bolumler, key=lambda b: b[1] - b[0])


def oyarak_yerlestir(etiketler: list[str], bas: int, bit: int, tur: str) -> list[str] | None:
    """[bas, bit] aralığını tur'a verir; aralığa giren başka türlerin flag'i aralığın dışında kalan parçalarıyla
    (BILOU yeniden kurularak) sürer. Başka bir flag tamamen aralığın içinde kalacaksa (o tür bu cümlede kaybolurdu)
    None: o zaman flag yanına konur. Ör. İPTAL "başka firmaya geçeceğim iptal edin" + RAKIP "başka firmaya
    geçeceğim" → RAKIP "başka firmaya geçeceğim", İPTAL "iptal edin"."""
    from .listeler import bilou_etiketleri, span_turu

    def parcalar(et):
        out, i = [], 0
        while i < len(et):
            t = span_turu(et[i])
            if t is None:
                i += 1
                continue
            j = i
            while j + 1 < len(et) and et[j][0] not in "LU" and span_turu(et[j + 1]) == t:
                j += 1
            out.append((i, j, t))
            i = j + 1
        return out

    yeni = ["O" if bas <= i <= bit else e for i, e in enumerate(etiketler)]
    for b, s, t in parcalar(etiketler):
        if s < bas or b > bit:
            continue
        kalan = [(b, bas - 1), (bit + 1, s)]
        kalan = [(x, y) for x, y in kalan if x <= y]
        if not kalan:
            return None
        for x, y in kalan:
            yeni[x:y + 1] = bilou_etiketleri(x, y, t)
    yeni[bas:bit + 1] = bilou_etiketleri(bas, bit, tur)
    return yeni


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


def sicaklik_oku(model: str) -> float:
    """Model klasöründeki calibration.json'dan sıcaklık (temperature); yoksa 1. Biçim bilinmediği için adında
    "temp" geçen ilk sayısal alan alınır."""
    yol = Path(model) / "calibration.json"
    if not yol.exists():
        return 1.0

    def ara(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if "temp" in str(k).lower() and isinstance(v, (int, float)) and v > 0:
                    return float(v)
            for v in x.values():
                if (b := ara(v)) is not None:
                    return b
        return None

    try:
        return ara(json.loads(yol.read_text(encoding="utf-8"))) or 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def karar(olas: dict[str, float], turler, esik: float, yontem: str = "ayri",
          sicaklik: float = 1.0) -> dict[str, float]:
    """Bir cümlenin ham olasılıklarından (türler + HICBIRI) bulunan türler.
    ayri (varsayılan): her tür kendi olasılığıyla eşiğe bakar.
    yaris (model sayfasının önerisi): seçenekler birbiriyle yarışır; olasılıklar logit/sıcaklık ile softmax'a
      çevrilir, kazanan "hiçbiri" değilse ve payı eşiği geçerse o tür. Doğrulamada aynı yakalamada daha çok alarm
      verdi (model "hiçbiri"ye düşük olasılık veriyor), bu yüzden varsayılan değil (K-031, docs/gliner_rakip.md)."""
    turler = list(turler)
    if yontem == "ayri":
        return {t: round(olas.get(t, 0.0), 3) for t in turler if olas.get(t, 0.0) >= esik}
    adlar = turler + ["HICBIRI"]
    lg = [math.log(max(min(olas.get(a, 0.0), 1 - 1e-6), 1e-6) / (1 - max(min(olas.get(a, 0.0), 1 - 1e-6), 1e-6)))
          / sicaklik for a in adlar]
    m = max(lg)
    us = [math.exp(x - m) for x in lg]
    pay = [u / sum(us) for u in us]
    en = max(range(len(adlar)), key=lambda i: pay[i])
    if adlar[en] == "HICBIRI" or pay[en] < esik:
        return {}
    return {adlar[en]: round(pay[en], 3)}


class AnlamBulucu:
    """Tembel yüklenir (ilk kullanımda); yüklenemezse bir kez uyarır ve kapalı kalır."""

    def __init__(self, model: str | None, esik: float = 0.9, toplu: int = 8, yontem: str = "ayri"):
        self.model_adi, self.esik, self.toplu, self.yontem = (model or "").strip(), esik, toplu, yontem
        self.sicaklik = sicaklik_oku(self.model_adi) if self.model_adi else 1.0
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
                    log.info("anlamdan bul açık: %s (eşik %.2f, yöntem %s, sıcaklık %.2f)", self.model_adi,
                             self.esik, self.yontem, self.sicaklik)
                except Exception:  # noqa: BLE001 — paket ya da model yoksa sistem anlamsız devam eder
                    self._hata = True
                    log.exception("anlam modeli yüklenemedi (%s); anlamdan bul kapalı. Kurulum: "
                                  "pip install -r backend/requirements-anlam.txt", self.model_adi)
            return self._model

    def bul(self, cumleler: list[str], tanimlar: dict[str, str],
            esikler: dict[str, float] | None = None) -> list[dict[str, float]]:
        """Her cümle için tür → olasılık (yalnız eşiği geçenler). tanimlar: tür kodu → Türkçe tanım;
        esikler: türe özel eşik (yoksa genel eşik)."""
        esikler = esikler or {}
        return [{t: p for t, p in o.items() if p >= esikler.get(t, self.esik)}
                for o in self.puanlar(cumleler, tanimlar)]

    def puanlar(self, cumleler: list[str], tanimlar: dict[str, str]) -> list[dict[str, float]]:
        """Eşiksiz: her cümle için tür → puan (ayri: modelin olasılığı; yaris: yarışı kazanan türün payı).
        Önizlemede eşik dağılımını göstermek için de kullanılır."""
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
        return [karar(olasiliklar(h), tanimlar, 0.0, self.yontem, self.sicaklik) for h in ham]
