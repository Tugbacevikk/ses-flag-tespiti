"""Prometheus metrikleri (GET /api/metrics, metin biçimi 0.0.4). Ek kütüphane gerekmez.

Prometheus ayarı (kimlik açıksa "rapor" rolünde bir anahtarla):
    scrape_configs:
      - job_name: ses-flag
        metrics_path: /api/metrics
        authorization: {credentials: <anahtar>}
        static_configs: [{targets: ["api:8001"]}]
Hazır Prometheus + Grafana: docker compose --profile izleme up -d (docker/izleme/).
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict


class IstekSayaci:
    """HTTP istek sayısı ve süresi (süreç içi; yol şablonla değil kaba gruplarla: çağrı kimliği sayı patlatmasın)."""

    KOVALAR = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)

    def __init__(self):
        self._kilit = threading.Lock()
        self.sayi: dict[tuple[str, str, str], int] = defaultdict(int)
        self.sure_toplam: dict[str, float] = defaultdict(float)
        self.sure_say: dict[str, int] = defaultdict(int)
        self.kova: dict[tuple[str, float], int] = defaultdict(int)
        self.baslangic = time.time()

    @staticmethod
    def grup(yol: str) -> str:
        p = [x for x in yol.split("/") if x]
        if len(p) >= 3 and p[1] == "calls":
            return "/api/calls/{id}" + ("/" + p[3] if len(p) > 3 else "")
        if len(p) >= 3 and p[1] in ("jobs", "veri"):
            return f"/api/{p[1]}/{{id}}"
        return "/" + "/".join(p[:2])

    def ekle(self, yontem: str, yol: str, kod: int, sure: float) -> None:
        g = self.grup(yol)
        with self._kilit:
            self.sayi[(yontem, g, str(kod))] += 1
            self.sure_toplam[g] += sure
            self.sure_say[g] += 1
            for k in self.KOVALAR:
                if sure <= k:
                    self.kova[(g, k)] += 1


def _satir(ad: str, deger, etiket: dict | None = None) -> str:
    if etiket:
        e = ",".join(f'{k}="{str(v).replace(chr(34), "")}"' for k, v in etiket.items())
        return f"{ad}{{{e}}} {deger}"
    return f"{ad} {deger}"


def metin(sayac: IstekSayaci, kuyruk_durum: dict, db: dict) -> str:
    """db: {"cagri": {durum: n}, "flag": {tur: n}, "analiz": {"n", "sure_toplam", "rtf_ort"}}."""
    s = ["# HELP flag_cagri Çağrı sayısı (duruma göre)", "# TYPE flag_cagri gauge"]
    s += [_satir("flag_cagri", n, {"durum": d}) for d, n in sorted(db["cagri"].items())]
    s += ["# HELP flag_flag Tespit edilen flag sayısı (türe göre)", "# TYPE flag_flag gauge"]
    s += [_satir("flag_flag", n, {"tur": t}) for t, n in sorted(db["flag"].items())]
    s += ["# HELP flag_kuyruk_bekleyen Kuyrukta bekleyen iş", "# TYPE flag_kuyruk_bekleyen gauge",
          _satir("flag_kuyruk_bekleyen", kuyruk_durum.get("bekleyen", 0)),
          "# HELP flag_kuyruk_islenmekte İşlenmekte olan iş", "# TYPE flag_kuyruk_islenmekte gauge",
          _satir("flag_kuyruk_islenmekte", kuyruk_durum.get("islenmekte", 0)),
          "# HELP flag_kuyruk_dlq Vazgeçilen iş (ölü mektup)", "# TYPE flag_kuyruk_dlq gauge",
          _satir("flag_kuyruk_dlq", kuyruk_durum.get("dlq", 0)),
          "# HELP flag_isci_canli Canlı işçi sayısı", "# TYPE flag_isci_canli gauge",
          _satir("flag_isci_canli", kuyruk_durum.get("isci", 0))]
    a = db["analiz"]
    s += ["# HELP flag_analiz_son100_sure_ort_saniye Son 100 analizin ortalama süresi", "# TYPE flag_analiz_son100_sure_ort_saniye gauge",
          _satir("flag_analiz_son100_sure_ort_saniye", round(a["sure_toplam"] / a["n"], 3) if a["n"] else 0),
          "# HELP flag_analiz_son100_rtf_ort Son 100 analizin ortalama RTF'si (analiz süresi / ses süresi)",
          "# TYPE flag_analiz_son100_rtf_ort gauge", _satir("flag_analiz_son100_rtf_ort", a["rtf_ort"] or 0)]
    with sayac._kilit:
        s += ["# HELP flag_http_istek_toplam HTTP istekleri", "# TYPE flag_http_istek_toplam counter"]
        s += [_satir("flag_http_istek_toplam", n, {"yontem": y, "yol": g, "kod": k})
              for (y, g, k), n in sorted(sayac.sayi.items())]
        s += ["# HELP flag_http_sure_saniye HTTP istek süresi", "# TYPE flag_http_sure_saniye histogram"]
        for g in sorted(sayac.sure_say):
            for k in sayac.KOVALAR:
                s.append(_satir("flag_http_sure_saniye_bucket", sayac.kova[(g, k)], {"yol": g, "le": k}))
            s.append(_satir("flag_http_sure_saniye_bucket", sayac.sure_say[g], {"yol": g, "le": "+Inf"}))
            s.append(_satir("flag_http_sure_saniye_sum", round(sayac.sure_toplam[g], 4), {"yol": g}))
            s.append(_satir("flag_http_sure_saniye_count", sayac.sure_say[g], {"yol": g}))
    s += ["# HELP flag_api_calisma_saniye API süreci kaç saniyedir açık", "# TYPE flag_api_calisma_saniye gauge",
          _satir("flag_api_calisma_saniye", round(time.time() - sayac.baslangic))]
    return "\n".join(s) + "\n"
