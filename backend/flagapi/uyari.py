"""Anlık uyarı (webhook): analiz biten çağrıda seçili flag türleri (varsayılan KÜFÜR, İPTAL) varsa bir adrese
JSON gönderir — Slack ve Teams "gelen webhook" adresleri {"text": ...} biçimini doğrudan gösterir; başka bir sistem
"cagri" alanındaki yapılandırılmış veriyi kullanabilir.

    UYARI_WEBHOOK=https://hooks.slack.com/services/...     (boşsa uyarı kapalı)
    UYARI_TURLER=KUFUR,IPTAL                                (hangi türler uyarı doğurur)
    UYARI_ARAYUZ=http://sunucu:8080                         (verilirse mesaja çağrının bağlantısı eklenir)

Mesajdaki metin KVKK maskesinden geçmiş hâlidir (numara/e-posta yok). Gönderim analizi bekletmez ve hata analizi
bozmaz: ayrı iş parçacığında, 5 sn zaman aşımıyla; başarısızlık yalnız log'a yazılır. Adresi yalnız şirket içi
kanallara verin (flag metni dışarı çıkar).
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.request

log = logging.getLogger(__name__)

TUR_AD = {"SIKAYET": "Şikâyet", "IPTAL": "İptal", "KUFUR": "Küfür", "IADE": "İade"}
KONUSMACI_AD = {"MUSTERI": "müşteri", "TEMSILCI": "temsilci", "BILINMIYOR": "?"}


def _sure(sn: float) -> str:
    sn = max(0, int(sn))
    return f"{sn // 60:02d}:{sn % 60:02d}"


def mesaj_kur(cagri: dict, flagler: list[dict], turler: set[str], arayuz: str | None = None) -> dict | None:
    """Uyarı gövdesi; ilgili flag yoksa None. cagri: {"id", "dosya", "sure", "ek_bilgi"}."""
    secili = [f for f in flagler if f["tur"] in turler]
    if not secili:
        return None
    sayi: dict[str, int] = {}
    for f in secili:
        sayi[f["tur"]] = sayi.get(f["tur"], 0) + 1
    ozet = ", ".join(f"{TUR_AD.get(t, t)} ×{n}" for t, n in sayi.items())
    satirlar = [f"⚠️ {cagri['dosya']}: {ozet}"]
    for f in secili[:5]:
        satirlar.append(f"• {_sure(f['bas'])} {TUR_AD.get(f['tur'], f['tur'])} ({KONUSMACI_AD.get(f['konusmaci'], f['konusmaci'])}): "
                        f"\"{f['metin'][:120]}\"")
    if len(secili) > 5:
        satirlar.append(f"… ve {len(secili) - 5} flag daha")
    if arayuz:
        satirlar.append(f"{arayuz.rstrip('/')}/?cagri={cagri['id']}")
    return {"text": "\n".join(satirlar),
            "cagri": {"id": cagri["id"], "dosya": cagri["dosya"], "sure": cagri.get("sure"),
                      "ek_bilgi": cagri.get("ek_bilgi") or {}, "flag_sayilari": sayi,
                      "flagler": [{k: f[k] for k in ("tur", "metin", "konusmaci", "bas", "bit")} for f in secili]}}


def gonder(adres: str, govde: dict, zaman_asimi: float = 5.0) -> bool:
    istek = urllib.request.Request(adres, data=json.dumps(govde, ensure_ascii=False).encode("utf-8"),
                                   headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
            return 200 <= r.status < 300
    except Exception as e:  # noqa: BLE001 — uyarı hatası analizi bozmaz
        log.warning("uyarı gönderilemedi (%s): %s", adres.split("/")[2] if "//" in adres else adres, e)
        return False


def arka_planda_gonder(adres: str, govde: dict) -> threading.Thread:
    t = threading.Thread(target=gonder, args=(adres, govde), daemon=True)
    t.start()
    return t
