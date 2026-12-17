"""Sistem kontrolü: kurulumdan sonra ve sorun olduğunda ilk çalıştırılacak komut. Hiçbir şeyi değiştirmez.

    python -m flagapi.kontrol            (backend klasöründen; Docker'da: docker compose exec api python -m flagapi.kontrol)
    python -m flagapi.kontrol --json     (izleme araçları için makine okunur çıktı)

Her satır: ✓ tamam · ! uyarı (çalışır ama dikkat) · ✗ hata (düzeltilmeli) ve ✗/! için ne yapılacağı.
Çıkış kodu: hata varsa 1, yoksa 0. Sırları (anahtar, şifre) yazmaz.
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .ayarlar import KOK, Ayarlar

TAMAM, UYARI, HATA = "✓", "!", "✗"


@dataclass
class Sonuc:
    durum: str
    baslik: str
    ayrinti: str = ""
    cozum: str = ""


def gizle(url: str) -> str:
    """Bağlantı adresindeki şifreyi gizler: postgresql://flag:gizli@db/flag → postgresql://flag:***@db/flag."""
    if "://" not in url or "@" not in url:
        return url
    bas, kalan = url.split("://", 1)
    kimlik, sunucu = kalan.rsplit("@", 1)
    kullanici = kimlik.split(":", 1)[0]
    return f"{bas}://{kullanici}:***@{sunucu}"


def paketler(a: Ayarlar) -> list[Sonuc]:
    out = [Sonuc(TAMAM, "Python", sys.version.split()[0])] if sys.version_info >= (3, 10) else \
        [Sonuc(HATA, "Python", sys.version.split()[0], "Python 3.10 ya da üstü gerekli")]
    gerekli = ["fastapi", "sqlalchemy", "alembic", "onnxruntime", "numpy", "soundfile"]
    if a.stt == "whisper":
        gerekli.append("faster_whisper")
    if a.redis_url:
        gerekli.append("redis")
    if a.db_url.startswith("postgresql"):
        gerekli.append("psycopg")
    if a.anlam_modeli:
        gerekli.append("gliner2")
    eksik = []
    for p in gerekli:
        try:
            importlib.import_module(p)
        except ImportError:
            eksik.append(p)
    if eksik:
        out.append(Sonuc(HATA, "Python paketleri", "eksik: " + ", ".join(eksik),
                         "pip install -r backend/requirements.txt" + (" -r backend/requirements-anlam.txt"
                                                                      if "gliner2" in eksik else "")))
    else:
        out.append(Sonuc(TAMAM, "Python paketleri", f"{len(gerekli)} gerekli paket kurulu"))
    return out


def _klasor(yol: str, dosyalar: tuple[str, ...]) -> list[str]:
    """Klasörde eksik dosyalar (klasör yoksa hepsi)."""
    k = Path(yol)
    return [d for d in dosyalar if not (k / d).exists()]


def modeller(a: Ayarlar) -> list[Sonuc]:
    from .stt import whisper_modeli

    out = []
    indir = "python src/modelleri_indir.py (internetsiz sunucuda: kurulum paketindeki modeller klasörü, MODELLER_DIR)"
    # flag modeli (topluluk: a+b)
    eksik = {x: _klasor(x, ("config.json", a.flag_onnx or "model.safetensors")) for x in a.flag_model_dir.split("+")}
    bozuk = {Path(x).name: e for x, e in eksik.items() if e}
    if bozuk:
        out.append(Sonuc(HATA, "Flag modeli", f"{a.flag_model_dir}: eksik {bozuk}",
                         f"modelleri indirin: {indir}; ya da FLAG_MODEL_DIR'i düzeltin"))
    else:
        out.append(Sonuc(TAMAM, "Flag modeli", " + ".join(Path(x).name for x in a.flag_model_dir.split("+"))
                         + f" ({a.flag_onnx or 'PyTorch'})"))
    # ses tanıma
    if a.stt == "whisper":
        m = whisper_modeli(a.whisper_model, KOK)
        if Path(m).exists() or "/" in m or "\\" in m:
            e = _klasor(m, ("model.bin",))
            out.append(Sonuc(HATA, "Ses tanıma (Whisper)", f"{m}: model.bin yok", f"modelleri indirin: {indir}")
                       if e else Sonuc(TAMAM, "Ses tanıma (Whisper)", Path(m).name))
        else:
            out.append(Sonuc(UYARI, "Ses tanıma (Whisper)", f"yerel model yok; '{m}' internetten indirilmeye çalışılacak",
                             f"internetsiz sunucuda açılmaz: {indir}"))
    elif a.stt == "yok":
        out.append(Sonuc(UYARI, "Ses tanıma", "STT_MOTORU=yok: ses yazıya çevrilmez (yalnız deneme)",
                         "üretimde STT_MOTORU=whisper"))
    else:
        out.append(Sonuc(TAMAM if Path(a.mihu_dir).exists() else HATA, "Ses tanıma", f"{a.stt}: {a.mihu_dir}",
                         "" if Path(a.mihu_dir).exists() else f"modelleri indirin: {indir}"))
    # isteğe bağlılar: yoksa sistem çalışır, o özellik kapalı olur
    for ad, yol, dosya, ozellik in (
            ("Rol modeli", a.rol_model_dir, "config.json", "mono kayıtta müşteri/temsilci tahmini zayıflar"),
            ("Konuşmacı-metin modeli", a.konusmaci_metin_dir, "config.json", "mono kayıtta konuşmacı ayırma zayıflar")):
        if yol in ("-", ""):
            continue
        out.append(Sonuc(TAMAM, ad, Path(yol).name) if not _klasor(yol, (dosya,))
                   else Sonuc(UYARI, ad, f"{yol} yok: {ozellik}", f"isteğe bağlı: {indir}"))
    for ad, yol in (("Konuşmacı ayırma (bölütleme)", a.diarizasyon_segment), ("Konuşmacı ayırma (ses izi)",
                                                                             a.diarizasyon_gomme)):
        if yol:
            out.append(Sonuc(TAMAM, ad, Path(yol).name) if Path(yol).exists()
                       else Sonuc(UYARI, ad, f"{yol} yok: mono kayıtta konuşmacılar ayrılmaz", f"isteğe bağlı: {indir}"))
    if a.anlam_modeli:
        yerel = Path(a.anlam_modeli).exists()
        out.append(Sonuc(TAMAM if yerel else UYARI, "Anlamdan bul (GLiNER)", a.anlam_modeli if yerel else
                         f"'{a.anlam_modeli}' yerel klasör değil: ilk kullanımda internetten indirilir",
                         "" if yerel else "internetsiz sunucuda yerel klasör verin (ANLAM_MODELI=/modeller/...)"))
    return out


def veritabani(a: Ayarlar) -> list[Sonuc]:
    from sqlalchemy import create_engine, func, inspect, select

    from .gocler import en_guncel, mevcut

    try:
        m = create_engine(a.db_url)
        with m.connect() as b:
            tablolar = set(inspect(b).get_table_names())
        surum, guncel = mevcut(m), en_guncel()
    except Exception as e:  # noqa: BLE001
        return [Sonuc(HATA, "Veritabanı", f"{gizle(a.db_url)}: bağlanılamadı ({type(e).__name__}: {str(e)[:120]})",
                      "DB_URL'i, veritabanı sunucusunun açık olduğunu ve şifreyi kontrol edin")]
    out = [Sonuc(TAMAM, "Veritabanı bağlantısı", gizle(a.db_url))]
    if surum is None and not tablolar:
        out.append(Sonuc(UYARI, "Veritabanı sürümü", "boş veritabanı", "API ilk açılışta tabloları kurar"))
    elif surum != guncel:
        out.append(Sonuc(HATA, "Veritabanı sürümü", f"{surum or 'göç öncesi kurulum'} · en güncel {guncel}",
                         "python -m flagapi.gocler yukselt (önce yedek alır); ya da API'yi yeniden başlatın"))
    else:
        from .db import Cagri

        with m.connect() as b:
            n = b.execute(select(func.count()).select_from(Cagri)).scalar()
        out.append(Sonuc(TAMAM, "Veritabanı sürümü", f"{surum} (güncel) · {n} çağrı"))
    if a.db_url.startswith("sqlite") and a.redis_url:
        out.append(Sonuc(UYARI, "Veritabanı türü", "SQLite + birden çok işçi",
                         "çok işçili kurulumda PostgreSQL kullanın (docker compose)"))
    return out


def kuyruk(a: Ayarlar) -> list[Sonuc]:
    if not a.redis_url:
        return [Sonuc(TAMAM, "Kuyruk", f"yerel mod (Redis yok): API kendi içinde {a.isci_sayisi} işçiyle çalışır")]
    try:
        import redis

        from .kuyruk import AKIS_HAFIF, AKISLAR, GRUP, RedisKuyruk

        r = redis.Redis.from_url(a.redis_url, socket_connect_timeout=3)
        r.ping()
        d = RedisKuyruk(r).durum()
        tuketici = {}
        for akis in AKISLAR:
            if r.exists(akis):
                for g in r.xinfo_groups(akis):
                    if (g["name"].decode() if isinstance(g["name"], bytes) else g["name"]) == GRUP:
                        tuketici[akis] = int(g["consumers"])
    except Exception as e:  # noqa: BLE001
        return [Sonuc(HATA, "Kuyruk (Redis)", f"{gizle(a.redis_url)}: {type(e).__name__}: {str(e)[:120]}",
                      "Redis'in açık olduğunu ve REDIS_URL'i kontrol edin")]
    out = [Sonuc(TAMAM, "Kuyruk (Redis)", f"bekleyen {d['bekleyen']} (hafif {d.get('hafif_bekleyen', 0)}) · "
                 f"işlenmekte {d['islenmekte']}")]
    ses = max((n for k, n in tuketici.items() if k != AKIS_HAFIF), default=0)
    hafif = tuketici.get(AKIS_HAFIF, 0)
    if not ses or not hafif:
        eksik = [x for x, n in (("ses işçisi (ISCI_ASAMA=stt)", ses), ("hafif işçi (ISCI_ASAMA=hafif)", hafif)) if not n]
        out.append(Sonuc(UYARI, "İşçiler", "kayıtlı değil: " + ", ".join(eksik) + " (hiç çalışmamış olabilir)",
                         "docker compose up -d isci isci-hafif (ya da python -m flagapi.isci --asama ...)"))
    else:
        out.append(Sonuc(TAMAM, "İşçiler", f"tüketici grubu: ses {ses}, hafif {hafif} (kayıtlı; o an açık olmayabilir)"))
    return out


def depolama(a: Ayarlar) -> list[Sonuc]:
    out = []
    try:
        a.depo.mkdir(parents=True, exist_ok=True)
        deneme = a.depo / ".kontrol"
        deneme.write_text("x")
        deneme.unlink()
        bos = shutil.disk_usage(a.depo).free / 1e9
        out.append(Sonuc(TAMAM if bos >= 5 else UYARI, "Ses deposu", f"{a.depo} · yazılabilir · boş {bos:.1f} GB",
                         "" if bos >= 5 else "diskte 5 GB'tan az yer var: SES_SAKLAMA_GUN'ü kısaltın ya da yer açın"))
    except OSError as e:
        out.append(Sonuc(HATA, "Ses deposu", f"{a.depo}: yazılamıyor ({e})", "DEPO_DIR'i ve izinleri kontrol edin"))
    return out


def guvenlik(a: Ayarlar) -> list[Sonuc]:
    from .yetki import kullanici_listesi

    out = []
    k = kullanici_listesi(a)
    out.append(Sonuc(TAMAM, "Kimlik", f"{len(k)} kullanıcı/anahtar tanımlı") if k else
               Sonuc(UYARI, "Kimlik", "anahtar tanımlı değil: API herkese açık",
                     "üretimde API_ANAHTARI ya da KULLANICILAR tanımlayın (README: Kimlik)"))
    if a.ses_sakla:
        out.append(Sonuc(TAMAM, "Saklama", f"ses {a.ses_saklama_gun} gün, metin {a.metin_saklama_gun} gün"))
    else:
        out.append(Sonuc(TAMAM, "Saklama", f"ses analizden sonra silinir · metin {a.metin_saklama_gun} gün"))
    if not a.maskeleme:
        out.append(Sonuc(UYARI, "Maskeleme", "kapalı: telefon, TC kimlik vb. metinde açık kalır",
                         "KVKK için MASKELEME=1"))
    return out


def hepsi(a: Ayarlar | None = None) -> list[Sonuc]:
    a = a or Ayarlar()
    out = []
    for bolum in (paketler, modeller, veritabani, kuyruk, depolama, guvenlik):
        try:
            out += bolum(a)
        except Exception as e:  # noqa: BLE001 — bir bölümün hatası raporu durdurmasın
            out.append(Sonuc(HATA, bolum.__name__, f"kontrol çalışmadı: {type(e).__name__}: {str(e)[:160]}"))
    return out


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    sonuclar = hepsi()
    if a.json:
        print(json.dumps([asdict(s) for s in sonuclar], ensure_ascii=False, indent=1))
    else:
        if os.name == "nt":  # Windows konsolunda ✓ ✗ işaretleri
            try:
                sys.stdout.reconfigure(encoding="utf-8")
            except (AttributeError, OSError):
                pass
        for s in sonuclar:
            print(f"{s.durum} {s.baslik}: {s.ayrinti}")
            if s.cozum and s.durum != TAMAM:
                print(f"    → {s.cozum}")
        h, u = sum(s.durum == HATA for s in sonuclar), sum(s.durum == UYARI for s in sonuclar)
        print(f"\n{len(sonuclar)} kontrol · {h} hata · {u} uyarı")
    sys.exit(1 if any(s.durum == HATA for s in sonuclar) else 0)


if __name__ == "__main__":
    main()
