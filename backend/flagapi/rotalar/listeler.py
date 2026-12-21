"""Özel flag türleri, kelime listeleri, listeleri eski çağrılara uygulama, anlamdan bul önizleme.

Model yeniden eğitilmeden şirketin kendi kelimeleriyle flag eklemesi/kaldırması (flagapi/listeler.py).
Okuma herkese açık; yazma yalnız yönetici (yetki.py: kalite rolü bu uçlara yazamaz)."""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, select

from ..db import Cagri, FlagTuruKaydi, Gorev, Inceleme, ListeIfadesi
from ..listeler import (YERLESIK, ayarlari_disa_aktar, ayarlari_ice_aktar, ifade_normal, ipucu_yaz, tara, tur_kimde,
                        tur_kodu, tur_listesi)
from ..semalar import TUR_KALIBI, AnlamOnizleIstegi, IfadeIstegi, TopluIfadeIstegi, TurGuncelleme, TurIstegi
from ..yetki import aktif_kullanici
from . import Baglam

ESKI_GOREV_SAAT = 6  # bu kadar saattir "sürüyor" görünen uygulama görevi takılmış sayılır


def kur(b: Baglam) -> APIRouter:
    r = APIRouter()
    Oturum = b.Oturum
    _cagri, _turler, _flag_sayilari = b.cagri, b.turler, b.flag_sayilari

    def _celisen_yaz(s, kodlar: list[str] | None, kendi: str) -> str | None:
        """Çelişen türler: var olan türler olmalı, kendisi olamaz (422)."""
        if not kodlar:
            return None
        var = _turler(s)
        yanlis = [k for k in kodlar if k not in var or k == kendi]
        if yanlis:
            raise HTTPException(422, f"çelişen tür olarak kullanılamaz: {', '.join(yanlis)}")
        return ",".join(dict.fromkeys(kodlar))

    # -------------------------------------------------------------- kelime listeleri ve özel flag türleri
    # Model yeniden eğitilmeden şirketin kendi kelimeleriyle flag eklemesi/kaldırması (flagapi/listeler.py).
    # Okuma herkese açık; yazma yalnız yönetici (yetki.py: kalite rolü bu uçlara yazamaz).
    @r.get("/api/flag-turleri")
    def flag_turleri():
        return tur_listesi(Oturum)

    @r.post("/api/flag-turleri", status_code=201)
    def flag_turu_ekle(istek: TurIstegi):
        with Oturum() as s:
            var = _turler(s)
            kod, n = tur_kodu(istek.ad), 2
            while kod in var:
                kod, n = f"{tur_kodu(istek.ad)[:13]}_{n}", n + 1
            s.add(FlagTuruKaydi(kod=kod, ad=istek.ad.strip(), renk=istek.renk, kimde=istek.kimde,
                                tanim=(istek.tanim or "").strip() or None, ipucu=ipucu_yaz(istek.ipucu),
                                anlam_esik=istek.anlam_esik, celisen=_celisen_yaz(s, istek.celisen, kod),
                                olusturan=aktif_kullanici.get()))
            s.commit()
        return next(t for t in tur_listesi(Oturum) if t["kod"] == kod)

    @r.patch("/api/flag-turleri/{kod}")
    def flag_turu_guncelle(kod: str, istek: TurGuncelleme):
        if kod in YERLESIK:
            raise HTTPException(422, "yerleşik türler (modelden) değiştirilemez; yalnız listelerine ifade eklenir")
        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "tür bulunamadı")
            for alan in ("ad", "renk", "kimde", "aktif"):
                deger = getattr(istek, alan)
                if deger is not None:
                    setattr(t, alan, deger.strip() if alan == "ad" else deger)
            if istek.tanim is not None:
                t.tanim = istek.tanim.strip() or None
            if istek.ipucu is not None:
                t.ipucu = ipucu_yaz(istek.ipucu)
            if istek.anlam_esik is not None:
                t.anlam_esik = istek.anlam_esik or None  # 0 → genel eşik
            if istek.celisen is not None:
                t.celisen = _celisen_yaz(s, istek.celisen, kod)
            s.commit()
        return next(t for t in tur_listesi(Oturum) if t["kod"] == kod)

    @r.delete("/api/flag-turleri/{kod}")
    def flag_turu_sil(kod: str):
        """Türü ve listelerini siler. Var olan çağrılardaki flag'leri "Eski çağrılara uygula" ile kalkar."""
        if kod in YERLESIK:
            raise HTTPException(422, "yerleşik türler silinemez")
        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "tür bulunamadı")
            s.execute(delete(ListeIfadesi).where(ListeIfadesi.tur == kod))
            s.delete(t)
            s.commit()
        return {"silindi": kod}

    @r.get("/api/listeler")
    def listeler(tur: str | None = None):
        with Oturum() as s:
            q = select(ListeIfadesi).order_by(ListeIfadesi.tur, ListeIfadesi.tip, ListeIfadesi.yazilis)
            if tur:
                q = q.where(ListeIfadesi.tur == tur)
            return [{"id": x.id, "tur": x.tur, "tip": x.tip, "ifade": x.yazilis, "ekleyen": x.ekleyen,
                     "zaman": x.zaman.isoformat()} for x in s.scalars(q)]

    @r.post("/api/listeler", status_code=201)
    def liste_ekle(istek: IfadeIstegi):
        normal = ifade_normal(istek.ifade)
        if len(normal) < 2:
            raise HTTPException(422, "ifade en az 2 harf olmalı")
        if len(normal.split()) > 8:
            raise HTTPException(422, "ifade en çok 8 kelime olabilir")
        with Oturum() as s:
            if istek.tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.tur}")
            if s.scalar(select(ListeIfadesi.id).where(ListeIfadesi.tur == istek.tur, ListeIfadesi.tip == istek.tip,
                                                       ListeIfadesi.ifade == normal)):
                raise HTTPException(409, "bu ifade listede zaten var")
            x = ListeIfadesi(tur=istek.tur, tip=istek.tip, ifade=normal, yazilis=" ".join(istek.ifade.split()),
                             ekleyen=aktif_kullanici.get())
            s.add(x)
            s.commit()
            return {"id": x.id, "tur": x.tur, "tip": x.tip, "ifade": x.yazilis, "ekleyen": x.ekleyen,
                    "zaman": x.zaman.isoformat()}

    @r.get("/api/flag-turleri/{kod}/ipucu-oner")
    def ipucu_onerisi(kod: str, tanim: str | None = Query(None, max_length=300, description="kaydedilmemiş tanım")):
        """Türün kelime listesinden (ve tanımından) ipucu önerisi: "isim kökleri + fiil kökleri" (düzeltilebilir).
        Liste boşsa tanımdan önerir; arayüz henüz kaydedilmemiş tanımı da gönderebilir."""
        from ..listeler import ipucu_kapsami, ipucu_oner

        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "özel tür yok")
            ifadeler = [x.yazilis or x.ifade for x in s.scalars(
                select(ListeIfadesi).where(ListeIfadesi.tur == kod, ListeIfadesi.tip == "ara"))]
            tanim = (tanim or "").strip() or t.tanim
        oneri = ipucu_oner(ifadeler, tanim)
        return {"oneri": oneri, "ifade_sayisi": len(ifadeler), "kapsanan": ipucu_kapsami(oneri, ifadeler)}

    def _ifadeler(s, tur: str, tip: str) -> list[str]:
        return [x.yazilis or x.ifade for x in s.scalars(
            select(ListeIfadesi).where(ListeIfadesi.tur == tur, ListeIfadesi.tip == tip))]

    @r.get("/api/listeler/ipucu-kapsam")
    def ipucu_kapsam(tur: str, ipucu: str = ""):
        """Yazılan ipucu listedeki "aranacak" ifadelerin kaçına uyuyor (arayüz yazarken canlı gösterir)."""
        from ..listeler import ipucu_bul, ipucu_coz

        with Oturum() as s:
            ifadeler = _ifadeler(s, tur.upper(), "ara")
        g = ipucu_coz(ipucu)
        uymayan = [x for x in ifadeler if not (g and ipucu_bul(g, x.split()))] if g else []
        return {"ifade_sayisi": len(ifadeler), "kapsanan": len(ifadeler) - len(uymayan) if g else 0,
                "kapsanmayan": uymayan[:20], "gruplar": [[" ".join(x) for x in grup] for grup in g]}

    @r.get("/api/listeler/dene")
    def cumle_dene(tur: str, metin: str, ipucu: str | None = None):
        """Bir cümlede bu türün kelime listesi ve ipucu ne yapar (model çalışmaz, anında): hangi aranacak / hariç
        ifade eşleşir, ipucuna uyuyor mu, anlamdan bul bu cümleye bakar mı. ipucu verilmezse türün kayıtlı ipucu."""
        from ..listeler import ifade_bul, ifade_normal, ipucu_bul, ipucu_coz
        from ..stt import tr_kucuk

        kelimeler = tr_kucuk(metin).split()[:120]
        tur = tur.upper()
        with Oturum() as s:
            ara, haric = _ifadeler(s, tur, "ara"), _ifadeler(s, tur, "haric")
            kayit = s.get(FlagTuruKaydi, tur)
            if ipucu is None:
                ipucu = kayit.ipucu if kayit else ""
            tanimli = bool(kayit and kayit.tanim)

        def bul(liste: list[str]) -> list[dict]:
            normal = [tuple(ifade_normal(x).split()) for x in liste]
            return [{"ifade": liste[i], "bas": b_, "bit": e} for b_, e, i in ifade_bul(normal, kelimeler)]

        a_, h_ = bul(ara), bul(haric)
        g = ipucu_coz(ipucu)
        uyan = ipucu_bul(g, kelimeler) if g else []
        eksik = [i for i, grup in enumerate(g) if not ipucu_bul([grup], kelimeler)] if g else []
        return {"kelimeler": kelimeler, "liste": a_, "haric": h_,
                "ipucu": {"var": bool(g), "uyan": uyan, "eksik_gruplar": eksik,
                          "gruplar": [[" ".join(x) for x in grup] for grup in g]},
                # anlamdan bul yalnız: tanım var, liste bulmadı, hariç yok, ipucu yoksa ya da uyuyorsa
                "anlam_bakar": tanimli and not a_ and not h_ and (not g or bool(uyan))}

    @r.post("/api/anlam/onizle")
    def anlam_onizle(istek: AnlamOnizleIstegi):
        """Kaydetmeden önce anlamdan bul denemesi (gorevler.anlam_onizle): model yalnız işçide çalışır. Genelde
        birkaç saniye; 25 sn.yi aşarsa (arayüzün istek süresi 30 sn) 202 + görev kimliği, arayüz izler."""
        if not b.anlam_acik():
            raise HTTPException(409, "anlamdan bul kapalı: sunucuda ANLAM_MODELI ayarlı değil (README)")
        return b.gorev_sonucu(b.gorev("anlam_onizle", istek.model_dump()), 25, hata_kodu=409)

    @r.get("/api/listeler/onizle")
    def liste_onizle(tur: str = Query(pattern=TUR_KALIBI), ifade: str = Query(min_length=2, max_length=200),
                     en_cok_cagri: int = Query(1000, ge=1, le=20000)):
        """Eklemeden önce: ifade son çağrılarda (türün arandığı konuşmacıda) kaç yerde geçiyor, örnek cümleler."""
        kimde = tur_kimde(Oturum, tur)
        if kimde is None:
            raise HTTPException(422, f"bilinmeyen flag türü: {tur}")
        normal = ifade_normal(ifade)
        if len(normal) < 2:
            raise HTTPException(422, "ifade en az 2 harf olmalı")
        x = tara(Oturum, kimde, [tuple(normal.split())], en_cok_cagri, ornek=6)
        return {"taranan_cagri": x["taranan_cagri"], "eslesme": x["eslesme"][0], "cagri": x["cagri"][0],
                "ornekler": x["ornekler"]}

    @r.get("/api/listeler/sayilar")
    def liste_sayilari(tur: str = Query(pattern=TUR_KALIBI), en_cok_cagri: int = Query(1000, ge=1, le=20000)):
        """Türün her ifadesi son çağrılarda kaç yerde / kaç çağrıda geçiyor (arayüzde ifade etiketindeki sayı)."""
        kimde = tur_kimde(Oturum, tur)
        if kimde is None:
            raise HTTPException(422, f"bilinmeyen flag türü: {tur}")
        with Oturum() as s:
            kayitlar = list(s.scalars(select(ListeIfadesi).where(ListeIfadesi.tur == tur)))
        out = {}
        for tip in ("ara", "haric"):
            liste = [x for x in kayitlar if x.tip == tip]
            if liste:
                t = tara(Oturum, kimde, [tuple(x.ifade.split()) for x in liste], en_cok_cagri)
                out.update({str(x.id): {"eslesme": e, "cagri": c} for x, e, c in zip(liste, t["eslesme"], t["cagri"])})
        return {"taranan_cagri": t["taranan_cagri"] if kayitlar else 0, "ifadeler": out}

    @r.post("/api/listeler/toplu", status_code=201)
    def liste_toplu_ekle(istek: TopluIfadeIstegi):
        """Çok ifadeyi tek seferde ekler; var olan, çok kısa ya da çok uzun ifadeler atlanır (hata vermez)."""
        parcalar = [" ".join(p.split()) for p in re.split(r"[\n\r,;]+", istek.metin)]
        with Oturum() as s:
            if istek.tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.tur}")
            var = set(s.scalars(select(ListeIfadesi.ifade).where(ListeIfadesi.tur == istek.tur,
                                                                 ListeIfadesi.tip == istek.tip)))
            eklenen, zaten, gecersiz = [], 0, []
            for p in parcalar:
                if not p:
                    continue
                normal = ifade_normal(p)
                if len(normal) < 2 or len(normal.split()) > 8 or len(p) > 200:
                    gecersiz.append(p[:60])
                    continue
                if normal in var:
                    zaten += 1
                    continue
                var.add(normal)
                s.add(ListeIfadesi(tur=istek.tur, tip=istek.tip, ifade=normal, yazilis=p,
                                   ekleyen=aktif_kullanici.get()))
                eklenen.append(p)
            if len(eklenen) > 5000:
                raise HTTPException(422, "tek seferde en çok 5000 ifade")
            s.commit()
        return {"eklenen": len(eklenen), "zaten_var": zaten, "gecersiz": gecersiz[:20], "gecersiz_sayi": len(gecersiz)}

    @r.delete("/api/listeler/{ifade_id}")
    def liste_sil(ifade_id: int):
        with Oturum() as s:
            x = s.get(ListeIfadesi, ifade_id)
            if x is None:
                raise HTTPException(404, "ifade bulunamadı")
            s.delete(x)
            s.commit()
        return {"silindi": ifade_id}

    @r.get("/api/ayarlar/disa-aktar")
    def ayarlari_indir():
        """Özel flag türleri + anlamdan bul ayarları + bütün kelime listeleri (JSON; test → canlı taşıma, yedek)."""
        from fastapi.responses import JSONResponse

        return JSONResponse(ayarlari_disa_aktar(Oturum),
                            headers={"Content-Disposition": 'attachment; filename="ses-flag-ayarlar.json"'})

    @r.post("/api/ayarlar/ice-aktar")
    def ayarlari_yukle(veri: dict, mod: str = Query("birlestir", pattern="^(birlestir|degistir)$")):
        """Ayar dosyasını yükler (yalnız yönetici). birlestir: var olanlar kalır; degistir: önce özel türler ve bütün
        listeler silinir. Hatalı dosyada hiçbir şey değişmez. Eski çağrılara uygulamak için ardından
        POST /api/listeler/uygula."""
        try:
            return ayarlari_ice_aktar(Oturum, veri, mod, aktif_kullanici.get())
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    def _uygulama(gr: Gorev | None) -> dict:
        """Görev kaydı → arayüzün beklediği "listeleri uygulama" durumu."""
        if gr is None:
            return {"durum": "hic"}
        il = dict(gr.ilerleme or {})
        d = {"durum": {"sirada": "calisiyor", "calisiyor": "calisiyor"}.get(gr.durum, gr.durum), "gorev_id": gr.id,
             "toplam": il.get("toplam", 0), "yapilan": il.get("yapilan", 0), "eklenen": il.get("eklenen", 0),
             "kalkan": il.get("kalkan", 0), "hata": il.get("hata", 0),
             "atlanan_incelenmis": il.get("atlanan_incelenmis", 0), "atlananlar": il.get("atlananlar", []),
             "baslangic": gr.olusturma.isoformat(), "baslatan": gr.baslatan}
        if gr.bitis:
            d["bitis"] = gr.bitis.isoformat()
        if gr.durum == "hata":
            d["mesaj"] = (gr.hata or "")[:300]
        return d

    def _son_uygulama(s) -> Gorev | None:
        return s.scalars(select(Gorev).where(Gorev.tur == "liste_uygula").order_by(Gorev.olusturma.desc())).first()

    @r.post("/api/listeler/uygula", status_code=202)
    def listeleri_uygula():
        """Güncel listeleri (ve modeli) bitmiş çağrılara yeniden uygular: görev olarak işçide çalışır, ilerleme
        veritabanında (yeniden başlatmaya dayanır). İnsan incelemesi/düzeltmesi olan çağrılara dokunulmaz.
        Durum: GET aynı yol."""
        with Oturum() as s:
            son = _son_uygulama(s)
            if son is not None and son.durum in ("sirada", "calisiyor"):
                # kuyruk mesajı kaybolduysa (ör. Redis verisi silindi) görev sonsuza dek "sürüyor" görünmesin
                yas = datetime.now(UTC).replace(tzinfo=None) - son.olusturma.replace(tzinfo=None)
                if yas < timedelta(hours=ESKI_GOREV_SAAT):
                    raise HTTPException(409, "uygulama zaten sürüyor")
                son.durum, son.hata = "hata", f"{ESKI_GOREV_SAAT} saatte bitmedi; yeni uygulama başlatıldı"
                s.commit()
            incelenmis = set(s.scalars(select(Inceleme.cagri_id).distinct()))
            bitmis = s.execute(select(Cagri.id, Cagri.dosya_adi).where(Cagri.durum == "bitti")
                               .order_by(Cagri.olusturma.desc())).all()
        idler = [i for i, _ in bitmis if i not in incelenmis]
        atlanan = [{"cagri_id": i, "dosya": d} for i, d in bitmis if i in incelenmis]
        gid = b.gorev("liste_uygula", {"idler": idler},
                      {"toplam": len(idler), "yapilan": 0, "eklenen": 0, "kalkan": 0, "hata": 0,
                       "atlanan_incelenmis": len(atlanan), "atlananlar": atlanan[:500]})
        with Oturum() as s:
            return _uygulama(s.get(Gorev, gid))

    @r.get("/api/listeler/uygula")
    def listeleri_uygulama_durumu():
        with Oturum() as s:
            return _uygulama(_son_uygulama(s))

    return r
