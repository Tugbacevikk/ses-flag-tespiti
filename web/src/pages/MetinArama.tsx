import { useState } from 'react'
import { ifadeEkle, metinAra, type MetinAramaCevabi, type MetinSonucu } from '../api'
import { bilgi, sureYaz } from '../lib/flagler'
import { FLAG_TURLERI, type FlagTuru } from '../types'

/** Bütün konuşma metninde arama. Hiçbir şeye flag koymaz: bulunan ifade, isteğe göre bir türün kelime listesine
 *  eklenir (Kelime Listeleri'ndeki ile aynı eşleşme; eski çağrılara orada "Uygula" ile işler). */
export default function MetinArama({ cagriAc }: { cagriAc: (id: string, dosya: string, bas?: number) => void }) {
  const [q, setQ] = useState('')
  const [dosya, setDosya] = useState('')
  const [konusmaci, setKonusmaci] = useState('MUSTERI')
  const [basTarih, setBasTarih] = useState('')
  const [bitTarih, setBitTarih] = useState('')
  const [flagsiz, setFlagsiz] = useState(false)
  const [sayfa, setSayfa] = useState(1)
  const [cevap, setCevap] = useState<MetinAramaCevabi | null>(null)
  const [aranan, setAranan] = useState('')
  const [hata, setHata] = useState<string | null>(null)
  const [yukleniyor, setYukleniyor] = useState(false)
  const [acik, setAcik] = useState<string | null>(null) // "+ listeye" açık satır
  const [eklendi, setEklendi] = useState<Record<string, string>>({})

  async function ara(s = 1) {
    if (q.trim().length < 2) { setHata('En az iki harf yazın.'); return }
    setHata(null); setYukleniyor(true); setAcik(null)
    try {
      setCevap(await metinAra({ q: q.trim(), konusmaci, dosya: dosya.trim(), basTarih, bitTarih, flagsiz, sayfa: s }))
      setAranan(q.trim()); setSayfa(s)
    } catch (e) { setHata(e instanceof Error ? e.message : String(e)) } finally { setYukleniyor(false) }
  }

  const sayfaSayisi = cevap ? Math.max(1, Math.ceil(cevap.toplam / 50)) : 1
  return (
    <>
      <form className="arama-suzgec" onSubmit={(e) => { e.preventDefault(); void ara(1) }}>
        <p className="soluk kucuk metin-arama-not">
          Flag'li olsun olmasın bütün konuşmalarda arar; <b>flag koymaz</b>. Bulduğunuz bir ifadeyi “+ listeye” ile bir
          türün kelime listesine ekleyebilirsiniz; eşleşme kelime listesiyle aynıdır (4+ harfli kelimeler ekli hâliyle de).
        </p>
        <div className="arama-alanlar">
          <label>Metinde geçen<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ör. ücret, fazla çekilmiş" autoFocus /></label>
          <label>Dosya adı<input value={dosya} onChange={(e) => setDosya(e.target.value)} placeholder="ör. 2026-12" /></label>
          <label>Konuşmacı
            <select value={konusmaci} onChange={(e) => setKonusmaci(e.target.value)}>
              <option value="">hepsi</option><option value="MUSTERI">Müşteri</option><option value="TEMSILCI">Temsilci</option>
            </select>
          </label>
          <label>Başlangıç<input type="date" value={basTarih} onChange={(e) => setBasTarih(e.target.value)} /></label>
          <label>Bitiş<input type="date" value={bitTarih} onChange={(e) => setBitTarih(e.target.value)} /></label>
          <label className="onay" title="Aranan kelimelerin üstünde hiçbir flag olmayan yerler: kaçırılmış olabilecekler">
            <input type="checkbox" checked={flagsiz} onChange={(e) => setFlagsiz(e.target.checked)} />
            Yalnız flag'siz yerler
          </label>
          <div className="arama-dugmeler">
            <button className="dugme" type="submit" disabled={yukleniyor}>{yukleniyor ? 'Aranıyor…' : 'Ara'}</button>
          </div>
        </div>
      </form>
      {hata && <div className="hata">{hata}</div>}
      {!cevap && !hata && (
        <div className="arama-bos"><b>Metinde arayın</b>Bir kelime ya da ifade yazıp “Ara”ya basın.</div>
      )}
      {cevap && (
        <>
          <div className="arama-ozet">
            <span><strong>{cevap.toplam}</strong> yer · <strong>{cevap.cagri_sayisi}</strong> çağrıda
              {!flagsiz && <> · <strong>{cevap.flagsiz_sayi}</strong> tanesinde flag yok</>}</span>
            <span className="kucuk soluk">en yeni {cevap.taranan_cagri} çağrı tarandı · satıra tıkla: çağrı o saniyede açılır</span>
          </div>
          {cevap.sonuclar.length === 0 ? (
            <div className="arama-bos"><b>“{aranan}” bulunamadı</b>Başka bir söyleyiş deneyin ya da süzgeçleri gevşetin.</div>
          ) : (
            <table className="arama-tablo">
              <thead><tr><th>Tarih</th><th>Dosya</th><th>Kim</th><th>Saniye</th><th>Cümle</th><th>Flag</th><th /></tr></thead>
              <tbody>
                {cevap.sonuclar.map((r) => {
                  const k = `${r.cagri_id}:${r.sira_no}:${r.eslesme[0]}`
                  return (
                    <Satir key={k} r={r} acik={acik === k} eklendi={eklendi[k]}
                      onAc={() => cagriAc(r.cagri_id, r.dosya, r.bas)} onListe={() => setAcik(acik === k ? null : k)}
                      onEklendi={(tur) => { setEklendi((x) => ({ ...x, [k]: tur })); setAcik(null) }} />
                  )
                })}
              </tbody>
            </table>
          )}
          {sayfaSayisi > 1 && (
            <div className="dugmeler">
              <button className="dugme ikincil" disabled={sayfa <= 1 || yukleniyor} onClick={() => void ara(sayfa - 1)}>← Önceki</button>
              <span className="kucuk soluk">{sayfa} / {sayfaSayisi}</span>
              <button className="dugme ikincil" disabled={sayfa >= sayfaSayisi || yukleniyor} onClick={() => void ara(sayfa + 1)}>Sonraki →</button>
            </div>
          )}
        </>
      )}
    </>
  )
}

function Satir({ r, acik, eklendi, onAc, onListe, onEklendi }: {
  r: MetinSonucu; acik: boolean; eklendi?: string
  onAc: () => void; onListe: () => void; onEklendi: (tur: string) => void
}) {
  const [b, e] = r.eslesme
  return (
    <>
      <tr onClick={onAc} title="Çağrıyı bu yerde aç" tabIndex={0} onKeyDown={(x) => x.key === 'Enter' && onAc()}>
        <td className="kucuk soluk">{r.tarih.slice(0, 16).replace('T', ' ')}</td>
        <td>{r.dosya}</td>
        <td className="kucuk">{r.konusmaci === 'MUSTERI' ? 'Müşteri' : r.konusmaci === 'TEMSILCI' ? 'Temsilci' : r.konusmaci}</td>
        <td className="kucuk">{sureYaz(r.bas)}</td>
        <td>
          {r.kelimeler.slice(0, b).join(' ')}{b > 0 && ' '}
          <mark className="metin-eslesme">{r.kelimeler.slice(b, e + 1).join(' ')}</mark>
          {e + 1 < r.kelimeler.length && ' '}{r.kelimeler.slice(e + 1).join(' ')}
        </td>
        <td className="kucuk">
          {r.cumle_flag.length === 0 ? <span className="soluk">yok</span> : r.cumle_flag.map((t) => (
            <span key={t} className="rozet" style={{ ['--renk' as string]: bilgi(t as FlagTuru).renk, opacity: r.eslesen_flag.includes(t) ? 1 : 0.55 }}
              title={r.eslesen_flag.includes(t) ? 'Aranan kelimelerin üstünde' : 'Aynı cümlede, başka kelimelerde'}>
              {bilgi(t as FlagTuru).kisa}
            </span>
          ))}
        </td>
        <td onClick={(x) => x.stopPropagation()}>
          {eklendi
            ? <span className="kucuk soluk">✓ {bilgi(eklendi as FlagTuru).ad} listesinde</span>
            : <button type="button" className="dugme metin" onClick={onListe} aria-expanded={acik}>+ listeye</button>}
        </td>
      </tr>
      {acik && (
        <tr className="metin-listeye"><td colSpan={7}>
          <ListeyeEkle ilk={r.kelimeler.slice(b, e + 1).join(' ')} onEklendi={onEklendi} />
        </td></tr>
      )}
    </>
  )
}

function ListeyeEkle({ ilk, onEklendi }: { ilk: string; onEklendi: (tur: string) => void }) {
  const [ifade, setIfade] = useState(ilk)
  const [tur, setTur] = useState<string>(FLAG_TURLERI.find((t) => !['SIKAYET', 'IPTAL', 'KUFUR', 'IADE'].includes(t)) ?? 'SIKAYET')
  const [mesgul, setMesgul] = useState(false)
  const [hata, setHata] = useState<string | null>(null)

  async function ekle() {
    if (ifade.trim().length < 2) { setHata('İfade en az iki harf olmalı.'); return }
    setMesgul(true); setHata(null)
    try { await ifadeEkle(tur, 'ara', ifade.trim()); onEklendi(tur) }
    catch (x) { setHata(x instanceof Error ? x.message : String(x)) } finally { setMesgul(false) }
  }

  return (
    <form className="metin-listeye-form" onSubmit={(x) => { x.preventDefault(); void ekle() }}>
      <label>İfade<input value={ifade} onChange={(x) => setIfade(x.target.value)} maxLength={200} autoFocus /></label>
      <label>Tür
        <select value={tur} onChange={(x) => setTur(x.target.value)}>
          {FLAG_TURLERI.map((t) => <option key={t} value={t}>{bilgi(t as FlagTuru).ad}</option>)}
        </select>
      </label>
      <button className="dugme" type="submit" disabled={mesgul}>{mesgul ? 'Ekleniyor…' : 'Aranacaklara ekle'}</button>
      <span className="kucuk soluk">Yeni çağrılarda hemen çalışır; eski çağrılar için Kelime Listeleri › “Uygula”.
        Tek ve genel kelimeler (“ücret”) çok yanlış alarm verir: ifadeyi gerekirse uzatın.</span>
      {hata && <span className="hata">{hata}</span>}
    </form>
  )
}
