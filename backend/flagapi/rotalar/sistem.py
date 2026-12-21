"""Sistem: sağlık, Prometheus metrikleri, işlem geçmişi (audit), arka plan görevlerinin durumu."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select, text

from ..db import Cagri, Flag, Gorev, Is, IslemGecmisi
from ..gorevler import gorev_ozet
from ..olcum import metin as metrik_metni
from ..yetki import aktif_kullanici
from . import Baglam


def kur(b: Baglam) -> APIRouter:
    r = APIRouter()
    a, Oturum, kuyruk = b.a, b.Oturum, b.kuyruk
    _cagri, _turler, _flag_sayilari = b.cagri, b.turler, b.flag_sayilari

    @r.get("/api/metrics")
    def metrikler():
        """Prometheus metin biçimi: çağrı/flag sayıları, kuyruk, canlı işçi, analiz süresi, HTTP istekleri."""
        from fastapi.responses import PlainTextResponse

        with Oturum() as s:
            cagri = dict(s.execute(select(Cagri.durum, func.count()).group_by(Cagri.durum)).all())
            flag = dict(s.execute(select(Flag.tur, func.count()).group_by(Flag.tur)).all())
            son = s.scalars(select(Is.sureler).where(Is.durum == "bitti").order_by(Is.bitis.desc()).limit(100)).all()
        sureler = [x.get("toplam_sn") for x in son if x and x.get("toplam_sn") is not None]
        rtf = [x.get("rtf") for x in son if x and x.get("rtf") is not None]
        db = {"cagri": cagri, "flag": flag, "analiz": {"n": len(sureler), "sure_toplam": sum(sureler),
                                                     "rtf_ort": round(sum(rtf) / len(rtf), 4) if rtf else None}}
        return PlainTextResponse(metrik_metni(b.sayac, kuyruk.durum(), db), media_type="text/plain; version=0.0.4")

    @r.get("/api/islem-gecmisi")
    def islem_gecmisi(kullanici: str | None = None, cagri_id: str | None = None,
                      sayfa: int = Query(1, ge=1), boyut: int = Query(100, ge=1, le=500)):
        """Audit log (yalnız yönetici): değiştirme istekleri ve reddedilen girişler, en yeni önce."""
        with Oturum() as s:
            q = select(IslemGecmisi)
            if kullanici:
                q = q.where(IslemGecmisi.kullanici == kullanici)
            if cagri_id:
                q = q.where(IslemGecmisi.cagri_id == cagri_id)
            toplam = s.scalar(select(func.count()).select_from(q.subquery()))
            satirlar = s.scalars(q.order_by(IslemGecmisi.id.desc()).offset((sayfa - 1) * boyut).limit(boyut)).all()
            return {"toplam": toplam, "sayfa": sayfa,
                    "kayitlar": [{"zaman": x.zaman.isoformat(), "kullanici": x.kullanici, "rol": x.rol,
                                  "yontem": x.yontem, "yol": x.yol, "durum_kodu": x.durum_kodu, "ip": x.ip,
                                  "cagri_id": x.cagri_id} for x in satirlar]}

    @r.get("/api/sistem-ayarlari")
    def sistem_ayarlari():
        """Canlı ayarlar (arayüzden değişir, yeniden başlatma gerekmez) + ortam değişkeniyle gelen salt okunur
        ayarlar. Değiştirme yalnız yönetici."""
        from ..canli_ayar import listele

        anlam = b.anlam_acik()
        salt = [
            {"baslik": "Kişisel veri maskeleme", "deger": "Açık" if a.maskeleme else "Kapalı",
             "aciklama": "TC kimlik, telefon, kart, IBAN gibi bilgiler metne yazılmadan maskelenir. Güvenlik için "
                         "yalnız sunucu ayarından (MASKELEME) değişir.", "uyari": not a.maskeleme},
            {"baslik": "Ses saklama süresi", "deger": f"{a.ses_saklama_gun} gün" if a.ses_saklama_gun else "Süresiz",
             "aciklama": "“Ses dosyalarını sakla” açıksa sesler bu kadar gün sonra silinir (SES_SAKLAMA_GUN)."},
            {"baslik": "Metin saklama süresi", "deger": f"{a.metin_saklama_gun} gün" if a.metin_saklama_gun else "Süresiz",
             "aciklama": "Çağrı metni ve flag'ler bu kadar gün sonra silinir (METIN_SAKLAMA_GUN)."},
            {"baslik": "Ses tanıma", "deger": a.stt + (f" · {Path(a.whisper_model).name}" if a.whisper_model else ""),
             "aciklama": "Kullanılan ses tanıma motoru ve modeli (STT_MOTORU, WHISPER_MODEL)."},
            {"baslik": "Flag modeli", "deger": "+".join(Path(x).name for x in a.flag_model_dir.split("+")),
             "aciklama": "Dört temel türü bulan model (FLAG_MODEL_DIR)."},
            {"baslik": "Anlamdan bul", "deger": "Açık" if anlam else "Kapalı",
             "aciklama": "Özel türleri tanımdan bulan model (ANLAM_MODELI)."},
            {"baslik": "Mono kayıtta konuşmacı", "deger": a.mono_rol,
             "aciklama": "Tek kanallı kayıtta roller sesten ve metinden tahmin edilir (MONO_ROL)."},
            {"baslik": "İş kuyruğu", "deger": "Redis (ayrı işçiler)" if a.redis_url else "Süreç içi",
             "aciklama": "Analizlerin nasıl sıraya konduğu (REDIS_URL)."},
            {"baslik": "Giriş", "deger": "Kullanıcı/anahtarla" if b.kullanicilar else "Kapalı (yalnız geliştirme)",
             "aciklama": "API'ye kimlerin erişebildiği (KULLANICILAR).", "uyari": not b.kullanicilar},
        ]
        return {"canli": listele(a, Oturum), "salt_okunur": salt}

    @r.put("/api/sistem-ayarlari")
    def sistem_ayarlari_kaydet(degerler: dict):
        """{anahtar: değer} (değer null → varsayılana dön). Hepsi doğrulanır; biri hatalıysa hiçbiri kaydedilmez."""
        from ..canli_ayar import kaydet, listele

        try:
            degisen = kaydet(a, Oturum, degerler, aktif_kullanici.get())
        except ValueError as e:
            raise HTTPException(422, str(e))
        return {"degisen": degisen, "canli": listele(a, Oturum)}

    @r.get("/api/saglik")
    def saglik():
        from ..canli_ayar import tazele

        tazele(a, Oturum)
        with Oturum() as s:
            s.execute(text("SELECT 1"))
            son = None if b.isleyici is not None else s.scalars(
                select(Cagri).where(Cagri.durum == "bitti").order_by(Cagri.bitis.desc())).first()
        d = {"durum": "ok", "kuyruk": kuyruk.durum(),
             "kimlik": "anahtar" if b.kullanicilar else "kapali", "api_surumu": "v1",
             "esikler": {"dusuk_guven": a.dusuk_guven, "stt_dusuk_guven": a.stt_dusuk_guven},
             "anlam": b.anlam_acik()}
        if b.isleyici is not None:
            d |= {"stt_motoru": b.isleyici.stt.ad, "model_surumu": b.isleyici.flag.surum}
        else:  # Redis modu: modeller işçide; ayarı ve son biten analizin gerçekten kullandığı modelleri göster
            d["ayar"] = {"stt_motoru": a.stt, "whisper_model": Path(a.whisper_model).name if a.whisper_model else None,
                         "flag_modeli": "+".join(Path(x).name for x in a.flag_model_dir.split("+"))}
            if son is not None:
                d["son_analiz"] = {"stt_motoru": son.stt_motoru, "model_surumu": son.model_surumu}
        return d

    @r.get("/api/kontrol")
    def sistem_kontrolu():
        """python -m flagapi.kontrol ile aynı denetimler (yalnız yönetici): modeller, veritabanı sürümü, kuyruk ve
        işçiler, depo, kimlik. Hiçbir şeyi değiştirmez."""
        from dataclasses import asdict

        from ..kontrol import HATA, UYARI, hepsi

        s = hepsi(a)
        return {"hata": sum(x.durum == HATA for x in s), "uyari": sum(x.durum == UYARI for x in s),
                "sonuclar": [asdict(x) for x in s]}

    @r.get("/api/gorevler/{gorev_id}")
    def gorev_durumu(gorev_id: str):
        """Arka plan görevi (yeniden flag'leme, listeleri uygulama, anlam önizleme): durum, ilerleme, sonuç."""
        with Oturum() as s:
            gr = s.get(Gorev, gorev_id)
            if gr is None:
                raise HTTPException(404, "görev bulunamadı")
            return gorev_ozet(gr)

    @r.get("/api/gorevler")
    def gorev_listesi(tur: str | None = None, durum: str | None = None, boyut: int = Query(50, ge=1, le=500)):
        with Oturum() as s:
            q = select(Gorev)
            if tur:
                q = q.where(Gorev.tur == tur)
            if durum:
                q = q.where(Gorev.durum == durum)
            return [{k: v for k, v in gorev_ozet(gr).items() if k != "sonuc"}
                    for gr in s.scalars(q.order_by(Gorev.olusturma.desc()).limit(boyut))]

    return r
