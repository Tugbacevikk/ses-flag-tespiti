import { useEffect, useState } from 'react'
import { ESIKLER, flagAra, type AramaCevabi } from '../api'
import { bilgi, KONULAR, KONU_AD, indir, sureYaz } from '../lib/flagler'
import { FLAG_TURLERI, type FlagTuru } from '../types'
import MetinArama from './MetinArama'

/** Bütün çağrılarda flag arama: tür, sözde geçen metin, dosya adı, konuşmacı, tarih. Satıra tıklayınca çağrı açılır. */
export default function FlagArama({ cagriAc }: { cagriAc: (id: string, dosya: string, bas?: number) => void }) {
  const [kip, setKip] = useState<'flag' | 'metin'>('flag')
  return (
    <div className="arama">
      <div className="secenek-grup arama-kip" role="tablist" aria-label="Neyde aransın">
        {([['flag', "Flag'lerde", 'konmuş flag\'leri süz'], ['metin', 'Tüm metinde', 'bütün konuşmalarda ara, flag koymaz']] as const)
          .map(([d, ad, acik]) => (
            <button key={d} type="button" role="tab" aria-selected={kip === d} className={kip === d ? 'secili' : ''}
              onClick={() => setKip(d)}><b>{ad}</b><span>{acik}</span></button>
          ))}
      </div>
      {kip === 'flag' ? <FlagSuz cagriAc={cagriAc} /> : <MetinArama cagriAc={cagriAc} />}
    </div>
  )
}

function FlagSuz({ cagriAc }: { cagriAc: (id: string, dosya: string, bas?: number) => void }) {
  const [turler, setTurler] = useState<FlagTuru[]>([])
  const [q, setQ] = useState('')
  const [dosya, setDosya] = useState('')
  const [konusmaci, setKonusmaci] = useState('')
  const [basTarih, setBasTarih] = useState('')
  const [bitTarih, setBitTarih] = useState('')
  const [dusukGuven, setDusukGuven] = useState(false)
  const [konu, setKonu] = useState('')
  const [kaynak, setKaynak] = useState<'' | 'model' | 'liste' | 'sozluk' | 'anlam'>('')
  const [eslesme, setEslesme] = useState<'herhangi' | 'cagri' | 'sira'>('herhangi')
  const [sayfa, setSayfa] = useState(1)
  const [cevap, setCevap] = useState<AramaCevabi | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [yukleniyor, setYukleniyor] = useState(false)

  async function ara(s = 1, secilen = turler) {
    setHata(null)
    setYukleniyor(true)
    try {
      setCevap(await flagAra({ turler: secilen, q: q.trim(), dosya: dosya.trim(), konusmaci, basTarih, bitTarih, sayfa: s, dusukGuven, konu, kaynak: kaynak || undefined, eslesme: secilen.length > 1 ? eslesme : 'herhangi' }))
      setSayfa(s)
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    } finally {
      setYukleniyor(false)
    }
  }

  useEffect(() => { void ara(1) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  function turDegistir(t: FlagTuru) {
    setTurler((x) => (x.includes(t) ? x.filter((y) => y !== t) : [...x, t]))
  }

  /** Özet rozetine tıklama: yalnız o türü göster (tekrar tıklayınca hepsi). */
  function yalnizTur(t: FlagTuru) {
    const yeni = turler.length === 1 && turler[0] === t ? [] : [t]
    setTurler(yeni)
    void ara(1, yeni)
  }

  const suzgecVar = turler.length > 0 || q || dosya || konusmaci || basTarih || bitTarih || dusukGuven || konu || kaynak
  function temizle() {
    setTurler([]); setQ(''); setDosya(''); setKonusmaci(''); setBasTarih(''); setBitTarih('')
    setDusukGuven(false); setKonu(''); setKaynak(''); setEslesme('herhangi')
    void ara(1, [])
  }
  const KAYNAK_AD: Record<string, string> = { model: 'model', liste: 'liste', sozluk: 'liste', anlam: 'tanım' }

  function csvIndir() {
    if (!cevap) return
    const satirlar = [['tarih', 'dosya', 'tür', 'konu', 'konuşmacı', 'saniye', 'söz', 'güven', 'cümle'],
      ...cevap.sonuclar.map((r) => [r.tarih.slice(0, 19).replace('T', ' '), r.dosya, bilgi(r.tur).ad, r.alt_kategori ? KONU_AD[r.alt_kategori] ?? r.alt_kategori : '', r.konusmaci,
        sureYaz(r.bas), r.metin, r.guven == null ? (r.kaynak === 'sozluk' || r.kaynak === 'liste' ? 'liste' : '') : r.guven.toFixed(2), r.cumle ?? ''])]
    const csv = satirlar.map((s) => s.map((h) => `"${String(h).replaceAll('"', '""')}"`).join(';')).join('\n')
    indir('flag_arama.csv', '﻿' + csv, 'text/csv')
  }

  const sayfaSayisi = cevap ? Math.max(1, Math.ceil(cevap.toplam / 50)) : 1
  return (
    <>
      <form className="arama-suzgec" onSubmit={(e) => { e.preventDefault(); void ara(1) }}>
        <div className="dugmeler">
          {FLAG_TURLERI.map((t) => (
            <button type="button" key={t} className={`dugme ikincil${turler.includes(t) ? ' etkin' : ''}`}
              style={{ color: bilgi(t).renk }} onClick={() => turDegistir(t)} aria-pressed={turler.includes(t)}>
              {bilgi(t).ad}
            </button>
          ))}
          <span className="soluk kucuk">{turler.length ? '' : 'tür seçilmezse hepsi'}</span>
          {turler.length > 1 && (
            <div className="secenek-grup eslesme" role="radiogroup" aria-label="Seçilen türler nasıl birleşsin">
              {([['herhangi', 'Herhangi biri', 'türlerden biri geçen flag\'ler'],
                 ['cagri', 'Hepsi aynı çağrıda', 'seçilen türlerin hepsinin geçtiği çağrılar'],
                 ['sira', 'Hepsi aynı sözde', 'aynı konuşma sırasında birlikte geçenler']] as const).map(([d, ad, acik]) => (
                <button type="button" key={d} role="radio" aria-checked={eslesme === d} title={acik}
                  className={eslesme === d ? 'secili' : ''} onClick={() => setEslesme(d)}>
                  <b>{ad}</b><span>{acik}</span>
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="arama-alanlar">
          <label>Sözde geçen<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ör. fatura, iptal" /></label>
          <label>Dosya adı<input value={dosya} onChange={(e) => setDosya(e.target.value)} placeholder="ör. 2026-12" /></label>
          <label>Konuşmacı
            <select value={konusmaci} onChange={(e) => setKonusmaci(e.target.value)}>
              <option value="">hepsi</option><option value="MUSTERI">Müşteri</option><option value="TEMSILCI">Temsilci</option>
            </select>
          </label>
          <label>Konu
            <select value={konu} onChange={(e) => setKonu(e.target.value)} title="Flag'in konusu (kural tabanlı, ilk sürüm)">
              <option value="">hepsi</option>
              {Object.entries(KONULAR).map(([tur, liste]) => (
                <optgroup key={tur} label={bilgi(tur as FlagTuru).ad}>
                  {liste.filter((k) => k !== 'diger').map((k) => <option key={`${tur}-${k}`} value={k}>{KONU_AD[k]}</option>)}
                </optgroup>
              ))}
              <option value="diger">Diğer</option>
            </select>
          </label>
          <label>Kaynak
            <select value={kaynak} onChange={(e) => setKaynak(e.target.value as typeof kaynak)} title="Flag'i ne buldu">
              <option value="">hepsi</option><option value="model">Model</option>
              <option value="liste">Kelime listesi</option><option value="anlam">Anlamdan (tanım)</option>
            </select>
          </label>
          <label>Başlangıç<input type="date" value={basTarih} onChange={(e) => setBasTarih(e.target.value)} /></label>
          <label>Bitiş<input type="date" value={bitTarih} onChange={(e) => setBitTarih(e.target.value)} /></label>
          <label className="onay" title={`Modelin güveni %${Math.round(ESIKLER.dusuk_guven * 100)} altında olan ve henüz kimsenin doğru/yanlış demediği flag'ler; en az emin olunan üstte`}>
            <input type="checkbox" checked={dusukGuven} onChange={(e) => setDusukGuven(e.target.checked)} />
            İncelenecekler (düşük güvenli)
          </label>
          <div className="arama-dugmeler">
            <button className="dugme" type="submit" disabled={yukleniyor}>{yukleniyor ? 'Aranıyor…' : 'Ara'}</button>
            {suzgecVar && <button className="dugme metin" type="button" onClick={temizle} disabled={yukleniyor}>Süzgeçleri temizle</button>}
          </div>
        </div>
      </form>
      {hata && <div className="hata">{hata}</div>}
      {cevap && (
        <>
          <div className="arama-ozet">
            <span><strong>{cevap.toplam}</strong> flag · <strong>{cevap.cagri_sayisi}</strong> çağrıda</span>
            {FLAG_TURLERI.filter((t) => cevap.ozet[t]).map((t) => (
              <button key={t} type="button" className={`rozet rozet-dugme${turler.length === 1 && turler[0] === t ? ' etkin' : ''}`}
                style={{ ['--renk' as string]: bilgi(t).renk }} onClick={() => yalnizTur(t)}
                title={turler.length === 1 && turler[0] === t ? 'Bütün türleri göster' : `Yalnız ${bilgi(t).ad} göster`}>
                {bilgi(t).kisa} {cevap.ozet[t]}
              </button>
            ))}
            {cevap.sonuclar.some((r) => r.guven != null && r.guven < ESIKLER.dusuk_guven) && (
              <span className="kucuk soluk arama-ipucu"><span className="dusuk-guven">%</span> turuncu güven: model emin değil, kontrol edin · satıra tıkla: çağrı o flag'de açılır</span>
            )}
            {cevap.sonuclar.length > 0 && <button className="dugme metin" onClick={csvIndir}>CSV indir (bu sayfa)</button>}
          </div>
          {cevap.sonuclar.length === 0 ? (
            <div className="arama-bos">
              <b>Bu süzgece uyan flag yok</b>
              Süzgeçleri gevşetmeyi deneyin: tarih aralığını genişletin, tür ya da kaynak seçimini kaldırın.
            </div>
          ) : (
            <table className="arama-tablo">
              <thead><tr><th>Tarih</th><th>Dosya</th><th>Tür</th><th>Konu</th><th>Kim</th><th>Saniye</th><th>Söz</th>
                <th title="Flag'i ne buldu: model, kelime listesi ya da türün tanımı (anlamdan bul)">Kaynak</th>
                <th title={`Modelin ne kadar emin olduğu. Turuncu: %${Math.round(ESIKLER.dusuk_guven * 100)} altı, dinleyip kontrol edin`}>Güven</th></tr></thead>
              <tbody>
                {cevap.sonuclar.map((r) => (
                  <tr key={r.flag_id} onClick={() => cagriAc(r.cagri_id, r.dosya, r.bas)} title="Çağrıyı bu flag'de aç"
                    tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && cagriAc(r.cagri_id, r.dosya, r.bas)}>
                    <td className="kucuk soluk">{r.tarih.slice(0, 16).replace('T', ' ')}</td>
                    <td>{r.dosya}</td>
                    <td><span className="rozet" style={{ ['--renk' as string]: bilgi(r.tur).renk }}>{bilgi(r.tur).kisa}</span></td>
                    <td className="kucuk soluk">{r.alt_kategori ? KONU_AD[r.alt_kategori] ?? r.alt_kategori : ''}</td>
                    <td className="kucuk">{r.konusmaci === 'MUSTERI' ? 'Müşteri' : r.konusmaci === 'TEMSILCI' ? 'Temsilci' : r.konusmaci}</td>
                    <td className="kucuk">{sureYaz(r.bas)}</td>
                    <td title={r.cumle && r.cumle !== r.metin ? `Cümlenin tamamı: ${r.cumle}` : undefined}>{r.metin}</td>
                    <td className="kucuk soluk">{r.kaynak ? KAYNAK_AD[r.kaynak] ?? r.kaynak : '—'}</td>
                    <td className={`kucuk ${r.guven != null && r.guven < ESIKLER.dusuk_guven ? 'dusuk-guven' : 'soluk'}`}
                      title={r.guven != null && r.guven < ESIKLER.dusuk_guven ? 'Model emin değil: dinleyip kontrol edin' : undefined}>
                      {r.guven == null ? '—' : `%${Math.round(r.guven * 100)}`}
                    </td>
                  </tr>
                ))}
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
