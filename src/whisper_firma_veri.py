"""FİRMA İÇİ ses tanıma verisi (K-041): arayüzde metni düzeltilmiş konuşma sıralarının sesini ve düzeltilmiş metnini
Whisper eğitimi için dışa aktarır. FİRMANIN SUNUCUSUNDA çalışır; çıktı firmadan çıkmaz, repoya ya da ortak modele
girmez (KVKK: çağrı sesi dışarı gönderilmez).

    python src/whisper_firma_veri.py --cikti data/firma_stt                  # backend/.env'deki veritabanı
    python src/whisper_firma_veri.py --cikti data/firma_stt --ayir 0.15      # çağrıların %15'i ölçüm için ayrılır
    python -u src/whisper_egit.py --model <birleşik whisper-tel2> --yerel data/firma_stt --adim 800 \\
        --cikti modeller/whisper-firma --ct2
    python src/whisper_olc.py modeller/whisper-tel2-ct2 modeller/whisper-firma-ct2 --adet 0 \\
        --gercek data/firma_stt_olcum --gercek-ad firma          # önce / sonra (ayrılan çağrılar)

Gereken: çağrının sesi saklanmış olmalı (Sistem → "Ses dosyalarını sakla" açık; pilot süresince). Sesi silinmiş
çağrıların düzeltmeleri sayılır ama aktarılamaz. Maskeli ([NUMARA], [EPOSTA]) kesitler alınmaz: model maske
yazmayı öğrenmesin. Çıktı: <çağrı>__<sıra>.wav (16 kHz mono, konuşanın kanalı) + .txt (düzeltilmiş metin).
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

PAY = 0.25  # kesitin başına/sonuna eklenen sn (ilk/son hece kırpılmasın)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cikti", default="data/firma_stt")
    ap.add_argument("--ayir", type=float, default=0.15, help="ölçüm için ayrılan çağrı oranı (<çıktı>_olcum klasörüne)")
    ap.add_argument("--db-url", help="verilmezse backend ayarlarından (DB_URL)")
    ap.add_argument("--en-az-sn", type=float, default=0.6)
    ap.add_argument("--en-cok-sn", type=float, default=29.0)
    ap.add_argument("--tohum", type=int, default=7)
    a = ap.parse_args()

    import soundfile as sf
    from sqlalchemy import select

    from flagapi.ayarlar import Ayarlar
    from flagapi.db import Cagri, Sira, baglan
    from flagapi.ses import SR, oku

    _, Oturum = baglan(a.db_url or Ayarlar().db_url)
    cikti, olcum = Path(a.cikti), Path(a.cikti + "_olcum")
    sayac = {"duzeltilen_sira": 0, "sessiz_cagri": 0, "maskeli": 0, "sure_disi": 0, "yazilan": 0}
    with Oturum() as s:
        satirlar = s.execute(select(Sira, Cagri).join(Cagri, Sira.cagri_id == Cagri.id)
                             .where(Sira.duzeltme.is_not(None)).order_by(Cagri.id, Sira.no)).all()
        cagrilar = sorted({c.id for _, c in satirlar})
        r = random.Random(a.tohum)
        ayrilan = set(r.sample(cagrilar, int(len(cagrilar) * a.ayir))) if len(cagrilar) >= 5 else set()
        sesler: dict[str, object] = {}
        sessiz: set[str] = set()
        for sira, c in satirlar:
            d = sira.duzeltme or {}
            metin = (d.get("metin") or "").strip()
            if not metin:
                continue
            sayac["duzeltilen_sira"] += 1
            if "[" in metin:
                sayac["maskeli"] += 1
                continue
            if c.id not in sesler:
                try:
                    sesler[c.id] = oku(c.yol) if Path(c.yol).exists() else None
                except Exception:  # noqa: BLE001 — bozuk / okunamayan ses
                    sesler[c.id] = None
            ses = sesler[c.id]
            if ses is None:
                sessiz.add(c.id)
                continue
            kanal = ses[sira.kanal] if sira.kanal is not None and sira.kanal < ses.shape[0] else ses.mean(axis=0)
            bas, bit = max(0.0, sira.bas - PAY), min(ses.shape[1] / SR, sira.bit + PAY)
            if not a.en_az_sn <= bit - bas <= a.en_cok_sn:
                sayac["sure_disi"] += 1
                continue
            hedef = olcum if c.id in ayrilan else cikti
            hedef.mkdir(parents=True, exist_ok=True)
            ad = f"{c.id}__{sira.no:04d}"
            sf.write(str(hedef / f"{ad}.wav"), kanal[int(bas * SR): int(bit * SR)], SR)
            (hedef / f"{ad}.txt").write_text(metin, encoding="utf-8")
            sayac["yazilan"] += 1
        sayac["sessiz_cagri"] = len(sessiz)
    print(f"düzeltilmiş sıra {sayac['duzeltilen_sira']} · yazılan kesit {sayac['yazilan']} "
          f"({len(cagrilar) - len(ayrilan)} çağrı eğitim → {cikti}, {len(ayrilan)} çağrı ölçüm → {olcum})")
    print(f"alınmayan: maskeli {sayac['maskeli']} · süresi uygun değil {sayac['sure_disi']} · "
          f"sesi silinmiş çağrı {sayac['sessiz_cagri']}")
    if sayac["sessiz_cagri"]:
        print("not: sesi silinmiş çağrıların düzeltmeleri aktarılamaz. Pilot süresince Sistem → \"Ses dosyalarını "
              "sakla\" açık olmalı.")
    if sayac["yazilan"] < 200:
        print("uyarı: 200 kesitten az; eğitim az kazandırır. Öneri: en az ~300 düzeltilmiş sıra (≈ 30–50 çağrı).")


if __name__ == "__main__":
    main()
