"""SQLite veritabanından silinmiş konuşma satırlarını, flag'leri ve incelemeleri kurtarma (K-051).

21.12.2026'daki 0008 göçünün ilk hâli SQLite'ta cagrilar tablosunu yeniden kurarken bağlı siralar, flagler,
incelemeler ve isler satırlarını sildi. SQLite silinen satırları hemen yok etmez: boşalan sayfalar dosyada serbest
sayfa olarak kalır, üzerlerine yeni veri yazılana kadar okunabilir. Bu betik dosyanın bütün sayfalarını okur
(SQLite dosya biçimi: tablo yaprak sayfaları, taşma zincirleri), satırları tablo yapısına göre tanır ve ÇAĞRISI HÂLÂ
VAR OLAN, şu an tabloda olmayan satırları yeni bir dosyaya geri yazar. Ek araç gerekmez.

Sınır: SQLite "secure_delete" açıkken (Debian/Ubuntu'nun sistem SQLite'ı) silinen satırlar sayfada sıfırlanır;
o zaman yalnız WAL günlüğündeki eski sayfa hâlleri kurtarılabilir. Windows'taki Python'un SQLite'ında kapalıdır.

Orijinal dosyaya dokunmaz: --kaynak bir KOPYA olmalı (yanındaki -wal dosyasıyla birlikte); sonuç --cikti dosyasıdır.
Metin yazdırmaz, yalnız sayı (KVKK).

    python src/vt_kurtar.py --kaynak D:/vt_kurtarma/flagapi.db --cikti D:/vt_kurtarma/flagapi_kurtarilan.db
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import struct
import sys
import tempfile
from contextlib import closing
from collections import Counter
from pathlib import Path

TABLOLAR = ("siralar", "flagler", "incelemeler", "isler")


# ---------------------------------------------------------------- SQLite dosya biçimi
def _varint(b: bytes, i: int) -> tuple[int, int]:
    v = 0
    for n in range(9):
        c = b[i + n]
        if n == 8:
            return (v << 8) | c, i + 9
        v = (v << 7) | (c & 0x7F)
        if c < 0x80:
            return v, i + n + 1
    return v, i + 9


def _deger(tur: int, b: bytes, i: int):
    """Kayıttaki bir alanın değeri ve kapladığı bayt."""
    if tur == 0:
        return None, 0
    if 1 <= tur <= 6:
        n = (1, 2, 3, 4, 6, 8)[tur - 1]
        return int.from_bytes(b[i:i + n], "big", signed=True), n
    if tur == 7:
        return struct.unpack(">d", b[i:i + 8])[0], 8
    if tur in (8, 9):
        return tur - 8, 0
    if tur >= 12:
        n = (tur - 12) // 2
        ham = b[i:i + n]
        if len(ham) < n:
            raise ValueError("eksik")
        return (ham.decode("utf-8") if tur % 2 else bytes(ham)), n
    raise ValueError("geçersiz tür")


def _kayit(p: bytes) -> list:
    bas_boy, i = _varint(p, 0)
    if bas_boy > len(p) or bas_boy < 1:
        raise ValueError("başlık")
    turler = []
    while i < bas_boy:
        t, i = _varint(p, i)
        if t in (10, 11):
            raise ValueError("ayrılmış tür")
        turler.append(t)
    j, out = bas_boy, []
    for t in turler:
        v, n = _deger(t, p, j)
        out.append(v)
        j += n
    if j > len(p):
        raise ValueError("taşma")
    return out


class Havuz:
    """Sayfa havuzu: veritabanı dosyasının sayfaları + WAL günlüğündeki BÜTÜN çerçeveler (sayfaların eski hâlleri
    dahil). Silinmeden önceki sayfa görüntüleri çoğu zaman WAL'da kalır; SQLite yalnız en son geçerli çerçeveyi
    kullanır, bu havuz hepsini okur."""

    def __init__(self, db: Path):
        veri = db.read_bytes()
        self.sayfa = struct.unpack(">H", veri[16:18])[0]
        self.sayfa = 65536 if self.sayfa == 1 else self.sayfa
        self.U = self.sayfa - veri[20]
        self.X = self.U - 35
        self.M = ((self.U - 12) * 32 // 255) - 23
        self.db = {n + 1: veri[n * self.sayfa:(n + 1) * self.sayfa] for n in range(len(veri) // self.sayfa)}
        self.wal: dict[int, list[bytes]] = {}  # sayfa no → çerçeveler (eskiden yeniye)
        wal = Path(str(db) + "-wal")
        if wal.exists():
            w = wal.read_bytes()
            if len(w) >= 32 and struct.unpack(">I", w[:4])[0] in (0x377F0682, 0x377F0683):
                ws = struct.unpack(">I", w[8:12])[0]
                if ws == self.sayfa:
                    for o in range(32, len(w) - 24 - ws + 1, 24 + ws):
                        no = struct.unpack(">I", w[o:o + 4])[0]
                        if no:
                            self.wal.setdefault(no, []).append(w[o + 24:o + 24 + ws])
        self.adet = max([*self.db, *self.wal, 0])

    def goruntuler(self):
        """Taranacak bütün sayfa görüntüleri: (sayfa no, görüntü)."""
        yield from self.db.items()
        for no, cerceveler in self.wal.items():
            for c in cerceveler:
                yield no, c

    def surumler(self, no: int) -> list[bytes]:
        """Bir sayfanın bilinen bütün hâlleri: dosyadaki, sonra WAL'dakiler (yeniden eskiye)."""
        return ([self.db[no]] if no in self.db else []) + list(reversed(self.wal.get(no, [])))

    def yuk(self, ilk: bytes, P: int, sonraki: int) -> list[bytes]:
        """Taşma zincirini izleyerek P baytlık yükü tamamlar. Her taşma sayfasının hangi hâlinin doğru olduğu
        bilinmediği için birkaç seçim denenir (dosyadaki / WAL'daki en yeni / en eski); farklı sonuçlar döner."""
        out = []
        for secim in (0, 1, -1):
            yuk, n, gorulen = bytearray(ilk), sonraki, set()
            while len(yuk) < P and 1 <= n <= self.adet and n not in gorulen:
                gorulen.add(n)
                s = self.surumler(n)
                if not s:
                    break
                t = s[secim] if -len(s) <= secim < len(s) else s[0]
                n = struct.unpack(">I", t[:4])[0]
                yuk += t[4:self.U]
            if len(yuk) >= P and bytes(yuk[:P]) not in out:
                out.append(bytes(yuk[:P]))
        return out


def sayfalardaki_satirlar(havuz: Havuz):
    """Bütün tablo yaprak sayfalarındaki (canlı, serbest bırakılmış ya da WAL'daki eski) hücreler → (rowid, alanlar)."""
    U, X, M = havuz.U, havuz.X, havuz.M
    for no, s in havuz.goruntuler():
        bas = 100 if no == 1 else 0
        if len(s) < bas + 8 or s[bas] != 0x0D:  # tablo yaprak sayfası
            continue
        hucre = struct.unpack(">H", s[bas + 3:bas + 5])[0]
        if hucre == 0 or hucre > (U - bas - 8) // 2:
            continue
        for k in range(hucre):
            try:
                ofs = struct.unpack(">H", s[bas + 8 + 2 * k: bas + 10 + 2 * k])[0]
                if not bas + 8 <= ofs < U:
                    continue
                P, i = _varint(s, ofs)
                rowid, i = _varint(s, i)
                if P <= X:
                    yukler = [s[i:i + P]]
                else:
                    K = M + ((P - M) % (U - 4))
                    yerel = K if K <= X else M
                    yukler = havuz.yuk(s[i:i + yerel], P, struct.unpack(">I", s[i + yerel:i + yerel + 4])[0])
                for y in yukler:
                    try:
                        yield rowid, _kayit(y)
                    except (ValueError, UnicodeDecodeError, struct.error, IndexError):
                        continue
            except (ValueError, UnicodeDecodeError, struct.error, IndexError):
                continue


def _boyut(tur: int) -> int:
    if tur in (0, 8, 9):
        return 0
    if 1 <= tur <= 6:
        return (1, 2, 3, 4, 6, 8)[tur - 1]
    if tur == 7:
        return 8
    if tur >= 12:
        return (tur - 12) // 2
    raise ValueError("tür")


def kazi(havuz: Havuz, cagri_idler: set[str], once_bayt: dict[str, int], sutun_sayisi: dict[str, int]):
    """Hücre başı ezilmiş (serbest sayfa listesine geçmiş ya da silinip boşluk bloğu olmuş) satırları bulur:
    sayfa görüntüsünde geçen her bilinen çağrı kimliği bir kaydın gövdesi olabilir; kimlikten geriye doğru kayıt
    başlığı aranır, başlıktaki türlerle kaydın boyu hesaplanır, taşma zinciri izlenir. → (tablo, alanlar)"""
    import re

    U, X, M = havuz.U, havuz.X, havuz.M
    desen = re.compile(rb"[0-9a-f]{32}")
    for _, veri in havuz.goruntuler():
        for m in desen.finditer(veri):
            cid = m.group().decode()
            if cid not in cagri_idler:
                continue
            for tablo, once in once_bayt.items():
                govde = m.start() - once  # kaydın gövdesi (cagri_id'den önceki sütunlar kadar geride)
                n_sut = sutun_sayisi[tablo]
                for hs in range(n_sut - 2, min(n_sut * 3 + 2, 64)):
                    bas = govde - hs
                    if bas < 0 or veri[bas] != hs:
                        continue
                    try:
                        turler, i = [], bas + 1
                        while i < govde:
                            t, i = _varint(veri, i)
                            turler.append(t)
                        if i != govde or not n_sut - 3 <= len(turler) <= n_sut or len(turler) < 2 or turler[1] != 77:
                            continue
                        P = hs + sum(_boyut(t) for t in turler)
                        if P <= X:
                            yukler = [veri[bas:bas + P]]
                        else:
                            K = M + ((P - M) % (U - 4))
                            yerel = K if K <= X else M
                            if bas + yerel + 4 > U:
                                continue
                            yukler = havuz.yuk(veri[bas:bas + yerel], P, struct.unpack(">I", veri[bas + yerel:bas + yerel + 4])[0])
                        for y in yukler:
                            if len(y) < P:
                                continue
                            try:
                                yield tablo, _kayit(y)
                            except (ValueError, UnicodeDecodeError, struct.error, IndexError):
                                continue
                    except (ValueError, UnicodeDecodeError, struct.error, IndexError):
                        continue


# ---------------------------------------------------------------- tanıma
def _json_liste(x) -> bool:
    if not isinstance(x, str) or not x.startswith("["):
        return False
    try:
        return isinstance(json.loads(x), list)
    except ValueError:
        return False


def _sayi(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


DENETIM = {
    "siralar": lambda r: isinstance(r.get("konusmaci"), str) and _sayi(r.get("bas")) and _json_liste(r.get("kelimeler")),
    "flagler": lambda r: isinstance(r.get("tur"), str) and r["tur"].upper() == r["tur"] and _sayi(r.get("kelime_bas"))
    and isinstance(r.get("metin"), str),
    "incelemeler": lambda r: isinstance(r.get("karar"), str) and r["karar"].islower() and _sayi(r.get("sira_no")),
    "isler": lambda r: isinstance(r.get("durum"), str) and isinstance(r.get("id"), str) and len(r["id"]) == 32,
}


def _q(ad: str) -> str:
    """Sütun adı tırnaklı ("not" gibi ayrılmış kelimeler için)."""
    return '"' + ad.replace('"', '""') + '"'


def _sutunlar(b: sqlite3.Connection, tablo: str) -> list[tuple[str, bool]]:
    """(ad, rowid takma adı mı): INTEGER PRIMARY KEY sütunu kayıtta NULL durur, değeri rowid'dir."""
    bilgi = b.execute(f"PRAGMA table_info({tablo})").fetchall()
    tek_pk = sum(1 for x in bilgi if x[5]) == 1
    return [(x[1], bool(x[5]) and tek_pk and x[2].upper() == "INTEGER") for x in bilgi]


def kurtar(kaynak: Path, cikti: Path) -> dict:
    if cikti.exists():
        raise SystemExit(f"{cikti} zaten var; üzerine yazılmaz (önceki yarım deneme ise silip yeniden çalıştırın)")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as gecici:
        # kaynağın (WAL dahil) tek dosyalık kopyası: WAL'daki sayfalar da ana dosyaya geçsin, kaynak hiç yazılmasın
        tek = Path(gecici) / "tek.db"
        for ek in ("", "-wal", "-shm"):
            if Path(str(kaynak) + ek).exists():
                shutil.copy2(str(kaynak) + ek, str(tek) + ek)
        with closing(sqlite3.connect(tek)) as b:
            b.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            b.execute("PRAGMA journal_mode=DELETE")
        shutil.copy2(tek, cikti)
        # tarama KAYNAĞIN kendisi üzerinden (WAL birleştirilmeden önceki bütün çerçeveler dahil)
        havuz = Havuz(kaynak)
        hucreler = list(sayfalardaki_satirlar(havuz))
        with closing(sqlite3.connect(tek)) as b:
            idler = {r[0] for r in b.execute("SELECT id FROM cagrilar")}
            yapilar = {t: _sutunlar(b, t) for t in TABLOLAR}
        # cagri_id ikinci sütun; öncesi: INTEGER PRIMARY KEY (kayıtta 0 bayt) ya da 32 karakterlik metin kimlik
        once = {t: (0 if y[0][1] else 32) for t, y in yapilar.items() if y[1][0] == "cagri_id"}
        kazilan = list(kazi(havuz, idler, once, {t: len(y) for t, y in yapilar.items()}))

    rapor: dict = {"okunan_hucre": len(hucreler), "kazilan": len(kazilan), "wal_cerceve": sum(len(v) for v in havuz.wal.values())}
    DOGAL = {"siralar": ("cagri_id", "no"), "flagler": ("cagri_id", "sira_no", "kelime_bas", "kelime_bit", "tur"),
             "incelemeler": ("cagri_id", "karar", "sira_no", "kelime_bas", "kelime_bit", "zaman"), "isler": ("id",)}
    with closing(sqlite3.connect(cikti)) as cb:
        cb.execute("PRAGMA foreign_keys=OFF")
        cagrilar = {r[0] for r in cb.execute("SELECT id FROM cagrilar")}
        for tablo in TABLOLAR:
            sut = _sutunlar(cb, tablo)
            adlar = [a for a, _ in sut]
            # isler'in birincil anahtarı metin: rowid değil "id" ile karşılaştır
            anahtar_rowid = any(r for _, r in sut)
            mevcut = ({r[0] for r in cb.execute(f"SELECT rowid FROM {tablo}")} if anahtar_rowid
                      else {r[0] for r in cb.execute(f"SELECT id FROM {tablo}")})
            eklenen = 0
            dogal = {tuple(r) for r in cb.execute(f"SELECT {', '.join(map(_q, DOGAL[tablo]))} FROM {tablo}")}
            adaylar = [(r, a) for r, a in hucreler] + [(None, a) for t, a in kazilan if t == tablo]
            for rowid, alanlar in adaylar:
                # ALTER TABLE ADD COLUMN'dan önce yazılmış satırda sondaki sütunlar eksik olur (NULL sayılır)
                if not len(sut) - 3 <= len(alanlar) <= len(sut):
                    continue
                alanlar = alanlar + [None] * (len(sut) - len(alanlar))
                kayit = {ad: (rowid if rid and v is None else v) for (ad, rid), v in zip(sut, alanlar)}
                if kayit.get("cagri_id") not in cagrilar or not DENETIM[tablo](kayit):
                    continue
                anahtar = rowid if anahtar_rowid else kayit.get("id")
                dk = tuple(kayit.get(a) for a in DOGAL[tablo])
                if (anahtar is not None and anahtar in mevcut) or dk in dogal:
                    continue
                try:
                    if anahtar_rowid and rowid is not None and rowid not in mevcut:
                        cb.execute(f"INSERT INTO {tablo} (rowid, {', '.join(map(_q, adlar))}) VALUES (?, {', '.join('?' * len(adlar))})",
                                   (rowid, *[kayit[a] for a in adlar]))
                    else:  # rowid bilinmiyor (kazılan): yeni numara verilir
                        yaz = [a for a, rid in sut if not (rid and anahtar_rowid)]
                        cb.execute(f"INSERT INTO {tablo} ({', '.join(map(_q, yaz))}) VALUES ({', '.join('?' * len(yaz))})",
                                   [kayit[a] for a in yaz])
                except sqlite3.IntegrityError:  # benzersizlik (ör. aynı çağrının aynı sıra no'su iki kez): ilki kalır
                    continue
                if anahtar is not None:
                    mevcut.add(anahtar)
                dogal.add(dk)
                eklenen += 1
            rapor[tablo] = eklenen
        cb.commit()
        rapor["flag_yeniden"] = flaglari_uret(cb)
        cb.commit()
        sirali = Counter(r[0] for r in cb.execute("SELECT cagri_id FROM siralar"))
        rapor["cagri_toplam"] = len(cagrilar)
        rapor["siralari_olan_cagri"] = sum(1 for c in cagrilar if sirali.get(c))
        rapor["bitti_ama_sirasiz"] = cb.execute(
            "SELECT COUNT(*) FROM cagrilar c WHERE c.durum='bitti' AND NOT EXISTS (SELECT 1 FROM siralar s WHERE s.cagri_id=c.id)"
        ).fetchone()[0]
        rapor["butunluk"] = cb.execute("PRAGMA integrity_check").fetchone()[0]
    return rapor


def flaglari_uret(cb: sqlite3.Connection) -> int:
    """Flag'i olmayan ama konuşma satırı olan çağrılarda flag'ler kelime etiketlerinden (BILOU) yeniden üretilir:
    çalışan sistemin kullandığı fonksiyonla (flagapi.tur_kurallari.sira_flaglari), model yeniden çalıştırılmadan; incelemede
    yapılan düzeltmeler etiketlere yansımış olduğundan aynen korunur."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from flagapi.tur_kurallari import sira_flaglari

    sut = [x[1] for x in cb.execute("PRAGMA table_info(flagler)")]
    eklenen = 0
    bos = [r[0] for r in cb.execute("SELECT c.id FROM cagrilar c WHERE EXISTS (SELECT 1 FROM siralar s WHERE s.cagri_id=c.id) "
                                    "AND NOT EXISTS (SELECT 1 FROM flagler f WHERE f.cagri_id=c.id)")]
    for cid in bos:
        model = (cb.execute("SELECT model_surumu FROM cagrilar WHERE id=?", (cid,)).fetchone() or [None])[0] or "kurtarildi"
        satirlar = cb.execute("SELECT no, konusmaci, kelimeler, kanal FROM siralar WHERE cagri_id=? ORDER BY no", (cid,)).fetchall()
        onceki = None
        for no, konusmaci, kelimeler, kanal in satirlar:
            kel = json.loads(kelimeler)
            for f in sira_flaglari(no, konusmaci, kel, kanal, onceki):
                kayit = {"cagri_id": cid, "model_surumu": model, **f}
                kayit = {k: v for k, v in kayit.items() if k in sut}
                cb.execute(f"INSERT INTO flagler ({', '.join(map(_q, kayit))}) VALUES ({', '.join('?' * len(kayit))})", list(kayit.values()))
                eklenen += 1
            onceki = kel
    return eklenen


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--kaynak", type=Path, required=True, help="veritabanının KOPYASI (orijinal değil); -wal dosyası yanında")
    ap.add_argument("--cikti", type=Path, required=True, help="kurtarılmış yeni veritabanı (yoksa oluşturulur)")
    a = ap.parse_args()
    r = kurtar(a.kaynak, a.cikti)
    print(f"WAL çerçevesi: {r['wal_cerceve']} · okunan hücre: {r['okunan_hucre']} · kazılan kayıt: {r['kazilan']}")
    print("kurtarılan satırlar:", ", ".join(f"{t} {r[t]}" for t in TABLOLAR))
    print(f"etiketlerden yeniden üretilen flag: {r['flag_yeniden']}")
    print(f"çağrı: {r['cagri_toplam']} · konuşma satırı olan: {r['siralari_olan_cagri']} · "
          f"bitmiş ama hâlâ boş: {r['bitti_ama_sirasiz']} · bütünlük: {r['butunluk']}")
    print(f"çıktı: {a.cikti} (kaynağa dokunulmadı)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
