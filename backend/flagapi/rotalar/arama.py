"""Flag Arama (bütün çağrılarda süzgeçli arama) ve özet rapor."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from ..db import Cagri, Flag, Inceleme, Sira
from ..semalar import TURLER
from . import Baglam


def kur(b: Baglam) -> APIRouter:
    r = APIRouter()
    Oturum = b.Oturum
    _cagri, _turler, _flag_sayilari = b.cagri, b.turler, b.flag_sayilari

    @r.get("/api/ara")
    def flag_ara(tur: list[str] = Query(default=[], description="SIKAYET / IPTAL / KUFUR / IADE (birden çok olabilir)"),
                 q: str | None = Query(None, description="flag'li sözde geçen metin (büyük/küçük harf duyarsız)"),
                 dosya: str | None = Query(None, description="dosya adında geçen metin"),
                 konusmaci: str | None = Query(None, description="MUSTERI / TEMSILCI"),
                 bas_tarih: str | None = Query(None, description="yükleme tarihi en erken (YYYY-AA-GG)"),
                 bit_tarih: str | None = Query(None, description="yükleme tarihi en geç (YYYY-AA-GG, dahil)"),
                 en_cok_guven: float | None = Query(None, ge=0, le=1,
                                                    description="yalnız modelin güveni bu değer ve altında olanlar"),
                 incelenmemis: bool = Query(False, description="henüz kimsenin doğru/yanlış demediği flag'ler"),
                 alt_kategori: list[str] = Query(default=[], description="konu: urun, gecikme, fiyat, abonelik, …"),
                 kaynak: str | None = Query(None, pattern="^(model|liste|sozluk|anlam)$",
                                            description="flag'i ne buldu: model, liste (kelime listesi), sozluk (küfür), "
                                                        "anlam (tanımdan, anlamdan bul)"),
                 eslesme: str = Query("herhangi", pattern="^(herhangi|cagri|sira)$",
                                      description="birden çok tür seçiliyse: herhangi = türlerden biri (birleşim); "
                                                  "cagri = seçilen türlerin HEPSİNİN geçtiği çağrılar; sira = hepsinin "
                                                  "aynı konuşma sırasında (aynı sözde) geçtiği yerler"),
                 sirala: str = Query("yeni", pattern="^(yeni|guven)$",
                                     description="yeni: en yeni çağrı önce; guven: en emin olunmayan önce"),
                 sayfa: int = Query(1, ge=1), boyut: int = Query(50, ge=1, le=500)):
        """Bütün çağrılarda flag arama: hangi çağrıda, hangi saniyede, kim, ne dedi. Sonuçlar en yeni çağrı önce;
        özet = süzgece uyan flag'lerin tür başına sayısı ve kaç ayrı çağrıda geçtiği."""
        from datetime import datetime, timedelta

        def tarih(x: str, ad: str) -> datetime:
            try:
                return datetime.fromisoformat(x)
            except ValueError:
                raise HTTPException(422, f"{ad} YYYY-AA-GG biçiminde olmalı") from None

        kosul = [Cagri.durum == "bitti"]
        turler = [t.upper() for t in tur if t]
        if turler:
            with Oturum() as s:
                if bad := [t for t in turler if t not in _turler(s)]:
                    raise HTTPException(422, f"bilinmeyen tür: {bad}")
        if turler:
            kosul.append(Flag.tur.in_(turler))
        if eslesme != "herhangi" and len(set(turler)) > 1:
            # kesişim: her seçilen tür için o çağrıda (ya da o sırada) en az bir flag olmalı
            from sqlalchemy import and_, exists
            from sqlalchemy.orm import aliased

            for t in set(turler):
                F2 = aliased(Flag)
                ayni = [F2.cagri_id == Flag.cagri_id, F2.tur == t]
                if eslesme == "sira":
                    ayni.append(F2.sira_no == Flag.sira_no)
                if konusmaci:
                    ayni.append(F2.konusmaci == konusmaci.upper())
                kosul.append(exists().where(and_(*ayni)))
        if q:
            from ..stt import tr_kucuk  # metin küçük harfle saklanır (STT çıktısı); İ/I için Türkçe küçültme

            kosul.append(Flag.metin.contains(tr_kucuk(q.strip())))
        if dosya:
            kosul.append(func.lower(Cagri.dosya_adi).contains(dosya.strip().lower()))
        if konusmaci:
            kosul.append(Flag.konusmaci == konusmaci.upper())
        if bas_tarih:
            kosul.append(Cagri.olusturma >= tarih(bas_tarih, "bas_tarih"))
        if bit_tarih:
            kosul.append(Cagri.olusturma < tarih(bit_tarih, "bit_tarih") + timedelta(days=1))
        if en_cok_guven is not None:
            kosul.append(Flag.guven <= en_cok_guven)
        if alt_kategori:
            kosul.append(Flag.alt_kategori.in_([x.lower() for x in alt_kategori if x]))
        if kaynak in ("liste", "sozluk"):  # küfür sözlüğü artık kelime listesinde (K-035); eski kayıtlar da "liste"
            kosul.append(Flag.model_surumu.in_(["liste", "sozluk"]))
        elif kaynak == "anlam":
            kosul.append(Flag.model_surumu == kaynak)
        elif kaynak == "model":
            kosul.append(Flag.model_surumu.not_in(["liste", "sozluk", "anlam"]))
        if incelenmemis:
            kosul.append(~Flag.id.in_(select(Inceleme.flag_id).where(Inceleme.flag_id.is_not(None))))
        with Oturum() as s:
            taban = select(Flag, Cagri).join(Cagri, Flag.cagri_id == Cagri.id).where(*kosul)
            toplam = s.scalar(select(func.count()).select_from(taban.subquery()))
            ozet = {t: n for t, n in s.execute(select(Flag.tur, func.count()).join(Cagri, Flag.cagri_id == Cagri.id)
                                                .where(*kosul).group_by(Flag.tur))}
            cagri_sayisi = s.scalar(select(func.count(func.distinct(Flag.cagri_id)))
                                    .join(Cagri, Flag.cagri_id == Cagri.id).where(*kosul))
            sira = ((Flag.guven.is_(None), Flag.guven, Cagri.olusturma.desc()) if sirala == "guven"
                    else (Cagri.olusturma.desc(), Flag.bas))
            satirlar = s.execute(taban.order_by(*sira)
                                 .offset((sayfa - 1) * boyut).limit(boyut)).all()
            # flag'in geçtiği cümlenin tamamı (flag metni cümlenin yalnız bir parçası olabilir: bağlam için)
            anahtar = {(f.cagri_id, f.sira_no) for f, _ in satirlar}
            cumle = {}
            if anahtar:
                for x in s.scalars(select(Sira).where(Sira.cagri_id.in_({c for c, _ in anahtar}))):
                    if (x.cagri_id, x.no) in anahtar:
                        cumle[(x.cagri_id, x.no)] = " ".join(k.get("metin", "") for k in (x.kelimeler or []))
            return {"toplam": toplam, "sayfa": sayfa, "ozet": ozet, "cagri_sayisi": cagri_sayisi,
                    "sonuclar": [{"flag_id": f.id, "cagri_id": c.id, "dosya": c.dosya_adi,
                                  "tarih": c.olusturma.isoformat(), "tur": f.tur, "metin": f.metin,
                                  "konusmaci": f.konusmaci, "bas": f.bas, "bit": f.bit, "sira_no": f.sira_no,
                                  "guven": f.guven, "kaynak": {"sozluk": "liste"}.get(f.model_surumu, f.model_surumu) if f.model_surumu in ("sozluk", "liste", "anlam") else "model",
                                  "alt_kategori": f.alt_kategori, "cumle": cumle.get((f.cagri_id, f.sira_no)),
                                  "ek_bilgi": c.ek_bilgi} for f, c in satirlar]}

    @r.get("/api/reports/summary")
    def ozet():
        with Oturum() as s:
            durumlar = dict(s.execute(select(Cagri.durum, func.count()).group_by(Cagri.durum)).all())
            flag_say = dict(s.execute(select(Flag.tur, func.count()).group_by(Flag.tur)).all())
            # incelenen flag'in türü: flag kaydından ya da (arayüz düzeltmesinde) incelemedeki "model_tur:" notundan
            karar: dict[tuple[str, str], int] = {}
            for i, ftur in s.execute(select(Inceleme, Flag.tur).outerjoin(Flag, Inceleme.flag_id == Flag.id)
                                     .where(Inceleme.karar.in_(["dogru", "yanlis", "tur_degisti"]))).all():
                tur = ftur or ((i.not_ or "").split("model_tur:", 1)[1].split()[0]
                               if "model_tur:" in (i.not_ or "") else None)
                if tur:
                    karar[(tur, i.karar)] = karar.get((tur, i.karar), 0) + 1
            eksik = dict(s.execute(select(Inceleme.dogru_tur, func.count()).where(Inceleme.karar == "eksik")
                                   .group_by(Inceleme.dogru_tur)).all())
            tur_ozet = {}
            for t in TURLER + tuple(sorted(set(flag_say) - set(TURLER))):  # özel türler de
                k = {kr: n for (tur, kr), n in karar.items() if tur == t}
                dogru, incelenen = k.get("dogru", 0), sum(k.values())
                tur_ozet[t] = {"flag": flag_say.get(t, 0), "incelenen": incelenen,
                               "kesinlik": round(dogru / incelenen, 3) if incelenen else None,
                               "model_kacirdi": eksik.get(t, 0)}
            konular: dict[str, dict[str, int]] = {}
            for tur, kat, n in s.execute(select(Flag.tur, Flag.alt_kategori, func.count())
                                         .where(Flag.alt_kategori.is_not(None)).group_by(Flag.tur, Flag.alt_kategori)):
                konular.setdefault(tur, {})[kat] = n
            return {"cagrilar": durumlar, "turler": tur_ozet, "alt_kategoriler": konular}

    return r
