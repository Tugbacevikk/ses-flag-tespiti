import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { veriAc, veriKaydet, veriListesi, type VeriDosyasi } from '../api'
import { DEMO_VERI } from '../demo'
import { araligiEtiketle, etiketTuru } from '../lib/bilou'
import { uyarilar } from '../lib/denetim'
import { FLAG_BILGI, indir } from '../lib/flagler'
import { FLAG_TURLERI, type FlagTuru, type VeriSatiri } from '../types'

type Filtre = 'hepsi' | 'bekleyen' | 'flagli' | 'flagsiz' | 'uyarili'
interface Secim { satir: number; bas: number; bit: number }

const diyalogId = (id: string) => id.replace(/_\d+$/, '')
const flagSayisi = (s: VeriSatiri) => s.etiketler.filter((e) => e[0] === 'B' || e[0] === 'U').length

export default function VeriInceleme() {
  const [satirlar, setSatirlar] = useState<VeriSatiri[] | null>(null)
  const [dosyaAdi, setDosyaAdi] = useState('')
  const [hata, setHata] = useState<string | null>(null)
  const [degisti, setDegisti] = useState(false)
  // yüklendiği andaki etiketler: hangi satırların düzeltildiğini saymak için
  const [orijinal, setOrijinal] = useState<Map<string, string>>(new Map())
  // sunucudan açıldıysa (data/bilou) dosya adı: kayıt sunucuya yapılır, indirme gerekmez
  const [sunucuAdi, setSunucuAdi] = useState<string | null>(null)
  const [sunucu, setSunucu] = useState<{ klasor: string; dosyalar: VeriDosyasi[] } | null | undefined>(undefined)
  const yukle = (veri: VeriSatiri[], ad: string, sunucuda: string | null = null) => {
    setSatirlar(veri)
    setDosyaAdi(ad)
    setSunucuAdi(sunucuda)
    // "ilk_etiketler": kaldığı yerden devam ederken düzeltme sayısı ilk hâline göre hesaplansın
    setOrijinal(new Map(veri.map((x) => [x.id, ((x.ilk_etiketler as string[] | undefined) ?? x.etiketler).join(' ')])))
  }
  const listeyiYenile = useCallback(() => { veriListesi().then(setSunucu) }, [])
  useEffect(() => { if (!satirlar) listeyiYenile() }, [satirlar, listeyiYenile])

  async function sunucudanAc(ad: string) {
    setHata(null)
    try {
      const d = await veriAc(ad)
      yukle(d.satirlar, d.kaynak, ad)
      setDegisti(false)
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    }
  }

  useEffect(() => {
    if (!degisti) return
    const uyar = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', uyar)
    return () => window.removeEventListener('beforeunload', uyar)
  }, [degisti])

  async function dosyaAc(f: File) {
    setHata(null)
    try {
      const metin = await f.text()
      const veri = metin.split(/\r?\n/).filter((l) => l.trim()).map((l, i) => {
        const s = JSON.parse(l) as VeriSatiri
        if (!Array.isArray(s.tokenler) || !Array.isArray(s.etiketler) || s.tokenler.length !== s.etiketler.length) {
          throw new Error(`${i + 1}. satır geçersiz: tokenler ve etiketler aynı uzunlukta olmalı`)
        }
        return s
      })
      if (!veri.length) throw new Error('Dosya boş')
      yukle(veri, f.name)
      setDegisti(false)
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    }
  }

  if (!satirlar) {
    return (
      <div className="yukleme-sayfa">
        {sunucu && (
          <section className="sunucu-dosyalari" aria-label="Sunucudaki veri dosyaları">
            <h2>Veri dosyaları</h2>
            <p className="soluk kucuk"><code>{sunucu.klasor}</code> · kayıtlar aynı klasöre <code>_kontrollu.jsonl</code> olarak yazılır</p>
            {sunucu.dosyalar.length === 0 && <p className="soluk">Klasörde dosya yok. Önce <code>src/donustur.py</code> çalıştır.</p>}
            <ul>
              {sunucu.dosyalar.map((d) => {
                const k = d.kontrollu
                return (
                  <li key={d.ad}>
                    <div>
                      <strong className="dosya-ad">{d.ad}</strong>
                      <span className="soluk kucuk">
                        {d.satir} satır
                        {k && ` · ${k.kontrol_edilen} kontrol edildi · ${k.duzeltilen} düzeltildi` +
                          (k.kontrol_edilen ? ` (%${Math.round((k.duzeltilen / k.kontrol_edilen) * 100)})` : '')}
                      </span>
                      {k && <div className="ilerleme-cubuk"><div style={{ width: `${(k.kontrol_edilen / d.satir) * 100}%` }} /></div>}
                    </div>
                    <button className="dugme" onClick={() => sunucudanAc(d.ad)}>{k ? 'Kaldığın yerden devam' : 'Aç'}</button>
                  </li>
                )
              })}
            </ul>
          </section>
        )}
        {sunucu === null && (
          <p className="soluk kucuk">Backend bağlı değil: dosyayı aşağıdan seçebilirsin, kontrol edince "Dışa aktar" ile indirirsin.</p>
        )}
        <label className="birak-alani">
          <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
            <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z M14 3v6h6 M8 13h8 M8 17h5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <h2>{sunucu ? 'Ya da bilgisayardan dosya seç' : 'Eğitim verisini aç'}</h2>
          <p className="soluk"><code>data/bilou/veri.jsonl</code> · <code>src/donustur.py</code> çıktısı</p>
          <input type="file" accept=".jsonl,.json,.txt" hidden onChange={(e) => e.target.files?.[0] && dosyaAc(e.target.files[0])} />
        </label>
        <div className="yukleme-alt">
          <button className="dugme ikincil" onClick={() => yukle(structuredClone(DEMO_VERI), 'ornek_veri.jsonl')}>
            Örnek veriyle dene
          </button>
        </div>
        {hata && <div className="hata">{hata}</div>}
        <div className="adimlar">
          <div><span>1</span>LLM'in etiketlediği diyalogları aç</div>
          <div><span>2</span>Hatalı etiketleri sürükleyip seç, 1·2·3 ile düzelt</div>
          <div><span>3</span>Her onayda otomatik kaydedilir (backend varsa); eğitimde kullan</div>
        </div>
      </div>
    )
  }

  return (
    <Inceleyici
      satirlar={satirlar}
      orijinal={orijinal}
      sunucuAdi={sunucuAdi}
      dosyaAdi={dosyaAdi}
      onDegis={(s) => { setSatirlar(s); setDegisti(true) }}
      onKaydet={() => setDegisti(false)}
      onKapat={() => {
        if (!degisti || confirm('Kaydedilmemiş değişiklikler var. Kapatılsın mı?')) {
          setSatirlar(null)
          setDegisti(false)
        }
      }}
      degisti={degisti}
    />
  )
}

function Inceleyici({ satirlar, orijinal, sunucuAdi, dosyaAdi, onDegis, onKaydet, onKapat, degisti }: {
  satirlar: VeriSatiri[]
  orijinal: Map<string, string>
  sunucuAdi: string | null
  dosyaAdi: string
  onDegis: (s: VeriSatiri[]) => void
  onKaydet: () => void
  onKapat: () => void
  degisti: boolean
}) {
  // diyalog → satır indexleri
  const diyaloglar = useMemo(() => {
    const m = new Map<string, number[]>()
    satirlar.forEach((s, i) => {
      const d = diyalogId(s.id)
      if (!m.has(d)) m.set(d, [])
      m.get(d)!.push(i)
    })
    return [...m.entries()].map(([id, idx]) => ({ id, idx }))
  }, [satirlar])

  const [filtre, setFiltre] = useState<Filtre>('hepsi')
  // kaldığı yerden: ilk kontrol edilmemiş diyalog açılır
  const [aktifId, setAktifId] = useState(() => (diyaloglar.find((d) => !d.idx.every((i) => satirlar[i].kontrol)) ?? diyaloglar[0])?.id)
  const [secim, setSecim] = useState<Secim | null>(null)
  const [etiketGoster, setEtiketGoster] = useState(false)
  const surukle = useRef(false)
  const kok = useRef<HTMLDivElement>(null)

  const durum = (idx: number[]) => ({
    kontrol: idx.every((i) => satirlar[i].kontrol),
    flag: idx.reduce((t, i) => t + flagSayisi(satirlar[i]), 0),
    uyari: idx.reduce((t, i) => t + uyarilar(satirlar[i]).length, 0),
  })

  const filtreli = diyaloglar.filter((d) => {
    const { kontrol, flag, uyari } = durum(d.idx)
    if (filtre === 'bekleyen') return !kontrol
    if (filtre === 'uyarili') return uyari > 0
    if (filtre === 'flagli') return flag > 0
    if (filtre === 'flagsiz') return flag === 0
    return true
  })
  const kontrolSayisi = diyaloglar.filter((d) => durum(d.idx).kontrol).length
  const duzeltildiMi = (x: VeriSatiri) => orijinal.get(x.id) !== x.etiketler.join(' ')
  const kontrolluSatir = satirlar.filter((x) => x.kontrol)
  const duzeltilen = kontrolluSatir.filter(duzeltildiMi).length
  const [aktarimMesaji, setAktarimMesaji] = useState<string | null>(null)
  // dosya açılınca odak sekme düğmesinde kalırsa ilk Enter onay yerine o düğmeye basar
  useEffect(() => { kok.current?.focus({ preventScroll: true }) }, [])
  // fareyle tıklanan liste/gezinme düğmeleri odağı tutmasın: sonraki Enter onaylasın
  const odakBirak = (e: React.MouseEvent<HTMLElement>) => { if (e.detail > 0) e.currentTarget.blur() }
  const aktif = diyaloglar.find((d) => d.id === aktifId) ?? diyaloglar[0]
  const aktifSira = filtreli.findIndex((d) => d.id === aktif.id)

  const gec = useCallback((yon: 1 | -1) => {
    const liste = filtreli.length ? filtreli : diyaloglar
    const i = liste.findIndex((d) => d.id === aktif.id)
    const yeni = liste[Math.min(liste.length - 1, Math.max(0, (i === -1 ? 0 : i + yon)))]
    if (yeni) { setAktifId(yeni.id); setSecim(null) }
  }, [filtreli, diyaloglar, aktif.id])

  const etiketle = useCallback((tur: FlagTuru | null) => {
    if (!secim) return
    const yeni = satirlar.slice()
    const s = yeni[secim.satir]
    yeni[secim.satir] = { ...s, etiketler: araligiEtiketle(s.etiketler, secim.bas, secim.bit, tur) }
    onDegis(yeni)
    setSecim(null)
  }, [secim, satirlar, onDegis])

  const kontrolEt = useCallback((deger: boolean, sonraki: boolean) => {
    const yeni = satirlar.slice()
    for (const i of aktif.idx) yeni[i] = { ...yeni[i], kontrol: deger }
    onDegis(yeni)
    if (sonraki) {
      // bir sonraki kontrol edilmemiş diyaloğa git
      const bas = diyaloglar.findIndex((d) => d.id === aktif.id)
      const sonra = [...diyaloglar.slice(bas + 1), ...diyaloglar.slice(0, bas)]
        .find((d) => !d.idx.every((i) => yeni[i].kontrol))
      if (sonra) { setAktifId(sonra.id); setSecim(null) }
    }
  }, [satirlar, aktif, diyaloglar, onDegis])

  useEffect(() => {
    const tus = (e: KeyboardEvent) => {
      if (!kok.current?.offsetParent) return // sekme gizliyken klavyeyi dinleme
      const hedef = e.target as HTMLElement
      if (hedef.closest('input:not([type=checkbox]), select, textarea')) return
      if (e.key === 'Enter' && hedef.closest('button')) return // odaktaki düğme kendi işini yapsın
      if (e.key === '1') etiketle('SIKAYET')
      else if (e.key === '2') etiketle('IPTAL')
      else if (e.key === '3') etiketle('KUFUR')
      else if (e.key === '4') etiketle('IADE')
      else if (e.key === '0' || e.key === 'Backspace' || e.key === 'Delete') etiketle(null)
      else if (e.key === 'Escape') setSecim(null)
      else if (e.key === 'Enter') kontrolEt(true, true)
      else if (e.key === 'ArrowRight') gec(1)
      else if (e.key === 'ArrowLeft') gec(-1)
      else return
      e.preventDefault()
    }
    const birak = () => { surukle.current = false }
    window.addEventListener('keydown', tus)
    window.addEventListener('mouseup', birak)
    return () => { window.removeEventListener('keydown', tus); window.removeEventListener('mouseup', birak) }
  }, [etiketle, kontrolEt, gec])

  // sunucuya kayıt: değişiklikten 1,5 sn sonra kendiliğinden (her Enter'da veri kaybolmasın)
  const [kayit, setKayit] = useState<{ durum: 'bos' | 'kaydediliyor' | 'kaydedildi' | 'hata'; mesaj?: string; zaman?: string }>({ durum: 'bos' })
  const kaydet = useCallback(async () => {
    if (!sunucuAdi) return
    setKayit({ durum: 'kaydediliyor' })
    try {
      const r = await veriKaydet(sunucuAdi, satirlar.map((x) => ({ ...x, duzeltildi: orijinal.get(x.id) !== x.etiketler.join(' ') })))
      setKayit({ durum: 'kaydedildi', mesaj: r.ad, zaman: new Date().toLocaleTimeString('tr-TR') })
      onKaydet()
    } catch (e) {
      setKayit({ durum: 'hata', mesaj: e instanceof Error ? e.message : String(e) })
    }
  }, [sunucuAdi, satirlar, orijinal, onKaydet])
  useEffect(() => {
    if (!sunucuAdi || !degisti) return
    const t = setTimeout(kaydet, 1500)
    return () => clearTimeout(t)
  }, [sunucuAdi, degisti, kaydet])

  function disaAktar() {
    const ad = dosyaAdi.replace(/(\.jsonl)?$/, '').replace(/_kontrollu$/, '') + '_kontrollu.jsonl'
    // her satıra "duzeltildi" eklenir: hangi etiketlerin elle değiştiği eğitim/ölçüm için bilinsin
    indir(ad, satirlar.map((x) => {
      const { ilk_etiketler: _, ...temiz } = x
      return JSON.stringify({ ...temiz, duzeltildi: duzeltildiMi(x) })
    }).join('\n') + '\n',
      'application/x-ndjson')
    setAktarimMesaji(ad)
    onKaydet()
  }

  const aktifDurum = durum(aktif.idx)
  const secimMetni = secim ? satirlar[secim.satir].tokenler.slice(Math.min(secim.bas, secim.bit), Math.max(secim.bas, secim.bit) + 1).join(' ') : ''

  return (
    <div className="inceleme" ref={kok} tabIndex={-1}>
      <aside className="diyalog-liste">
        <div className="ilerleme">
          <div className="ilerleme-ust">
            <strong>{kontrolSayisi} / {diyaloglar.length}</strong>
            <span className="soluk kucuk">diyalog kontrol edildi</span>
          </div>
          <div className="ilerleme-cubuk"><div style={{ width: `${(kontrolSayisi / diyaloglar.length) * 100}%` }} /></div>
          {kontrolluSatir.length > 0 && (
            <p className="kucuk duzeltme-sayaci">
              <strong>{duzeltilen}</strong> / {kontrolluSatir.length} kontrol edilen satır düzeltildi
              {' '}<span className="soluk">(%{Math.round((duzeltilen / kontrolluSatir.length) * 100)})</span>
            </p>
          )}
        </div>
        <select value={filtre} onChange={(e) => setFiltre(e.target.value as Filtre)} aria-label="Filtre">
          <option value="hepsi">Tümü ({diyaloglar.length})</option>
          <option value="bekleyen">Kontrol bekleyen</option>
          <option value="flagli">Flag içeren</option>
          <option value="flagsiz">Flag içermeyen</option>
          <option value="uyarili">Uyarılı ({diyaloglar.filter((d) => durum(d.idx).uyari > 0).length})</option>
        </select>
        <ul>
          {filtreli.map((d) => {
            const { kontrol, flag, uyari } = durum(d.idx)
            return (
              <li key={d.id}>
                <button className={`diyalog-oge ${d.id === aktif.id ? 'aktif' : ''}`} onClick={(e) => { setAktifId(d.id); setSecim(null); odakBirak(e) }}>
                  <span className={`nokta ${kontrol ? 'tamam' : ''}`} aria-label={kontrol ? 'kontrol edildi' : 'bekliyor'} />
                  <span className="diyalog-ad" title={d.id}>{d.id.replace(/^gercek_/, '')}</span>
                  {uyari > 0 && <span className="uyari-rozet" title={`${uyari} uyarı`}>!</span>}
                  <span className="soluk kucuk">{flag ? `${flag} flag` : '—'}</span>
                </button>
              </li>
            )
          })}
          {filtreli.length === 0 && <li className="soluk kucuk bosluk">Bu filtrede diyalog yok.</li>}
        </ul>
        <div className="liste-alt">
          {sunucuAdi ? (
            <>
              <button className="dugme" onClick={kaydet} disabled={kayit.durum === 'kaydediliyor'}>
                Kaydet{degisti && <span className="degisti-nokta" title="Kaydedilmemiş değişiklik" />}
              </button>
              <p className={`kucuk kayit-durumu ${kayit.durum}`} role="status">
                {kayit.durum === 'kaydediliyor' && 'Kaydediliyor…'}
                {kayit.durum === 'kaydedildi' && <>✓ <code>data/bilou/{kayit.mesaj}</code> · {kayit.zaman}</>}
                {kayit.durum === 'hata' && `Kaydedilemedi: ${kayit.mesaj}`}
                {kayit.durum === 'bos' && (degisti ? 'Değişiklik var, birazdan kaydedilecek' : 'Her onayda otomatik kaydedilir')}
              </p>
              <button className="dugme metin" onClick={disaAktar}>Bilgisayara indir</button>
            </>
          ) : (
            <button className="dugme" onClick={disaAktar}>
              Dışa aktar{degisti && <span className="degisti-nokta" title="Kaydedilmemiş değişiklik" />}
            </button>
          )}
          <button className="dugme metin" onClick={onKapat}>Dosyayı kapat</button>
          {aktarimMesaji && (
            <p className="kucuk aktarim-mesaji" role="status">
              <strong>{aktarimMesaji}</strong> tarayıcının <strong>İndirilenler</strong> klasörüne kaydedildi.
              Projeye taşı: <code>data/bilou/</code>
            </p>
          )}
        </div>
      </aside>

      <section className="diyalog-icerik">
        <div className="diyalog-baslik">
          <div>
            <h2>{aktif.id}</h2>
            <p className="soluk kucuk">{dosyaAdi} · {aktifSira === -1 ? '–' : aktifSira + 1} / {filtreli.length}</p>
          </div>
          <div className="dugmeler">
            <label className="anahtar kucuk">
              <input type="checkbox" checked={etiketGoster} onChange={(e) => setEtiketGoster(e.target.checked)} />
              BILOU etiketlerini göster
            </label>
            <button className="dugme ikincil" onClick={(e) => { gec(-1); odakBirak(e) }} aria-label="Önceki">←</button>
            <button className="dugme ikincil" onClick={(e) => { gec(1); odakBirak(e) }} aria-label="Sonraki">→</button>
            {aktifDurum.kontrol ? (
              <button className="dugme ikincil" onClick={(e) => { kontrolEt(false, false); odakBirak(e) }}>✓ Kontrol edildi</button>
            ) : (
              <button className="dugme" onClick={(e) => { kontrolEt(true, true); odakBirak(e) }}>Onayla ve sonraki ↵</button>
            )}
          </div>
        </div>

        <div className="arac-cubugu" aria-live="polite">
          {secim ? (
            <>
              <span className="secim-metni">Seçili: <strong>“{secimMetni}”</strong></span>
              {FLAG_TURLERI.map((t, i) => (
                <button key={t} className="dugme etiket-dugme" style={{ '--renk': FLAG_BILGI[t].renk } as React.CSSProperties} onClick={() => etiketle(t)}>
                  <kbd>{i + 1}</kbd>{FLAG_BILGI[t].ad}
                </button>
              ))}
              <button className="dugme ikincil" onClick={() => etiketle(null)}><kbd>0</kbd>Temizle</button>
            </>
          ) : (
            <span className="soluk kucuk">
              Müşteri sırasındaki kelimeleri sürükleyerek seç (ya da tıkla, <kbd>Shift</kbd>+tıkla). <kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> <kbd>4</kbd> etiketler,
              <kbd>0</kbd> temizler, <kbd>↵</kbd> onaylar, <kbd>←</kbd><kbd>→</kbd> gezer.
            </span>
          )}
        </div>

        <div className="satirlar">
          {aktif.idx.map((si) => {
            const s = satirlar[si]
            const musteri = s.konusmaci === 'MUSTERI'
            const u = uyarilar(s)
            return (
              <div key={s.id} className={`veri-satir ${musteri ? 'musteri' : 'temsilci'}`}>
                {u.length > 0 && (
                  <ul className="satir-uyarilari">{u.map((x, i) => <li key={i}>⚠ {x}</li>)}</ul>
                )}
                <div className="konusmaci">{musteri ? 'Müşteri' : s.konusmaci === 'TEMSILCI' ? 'Temsilci' : s.konusmaci}</div>
                <div className={`tokenler ${etiketGoster ? 'etiketli' : ''}`}>
                  {s.tokenler.map((tok, j) => {
                    const tur = etiketTuru(s.etiketler[j])
                    const on = s.etiketler[j][0]
                    const secili = secim?.satir === si && j >= Math.min(secim.bas, secim.bit) && j <= Math.max(secim.bas, secim.bit)
                    return (
                      <span
                        key={j}
                        className={[
                          'token',
                          tur ? `flag ${on === 'B' || on === 'U' ? 'flag-bas' : ''} ${on === 'L' || on === 'U' ? 'flag-son' : ''}` : '',
                          secili ? 'secili' : '',
                          musteri ? 'secilebilir' : '',
                        ].join(' ')}
                        style={tur ? ({ '--renk': FLAG_BILGI[tur].renk } as React.CSSProperties) : undefined}
                        onMouseDown={(e) => {
                          if (!musteri) return
                          e.preventDefault()
                          if (e.shiftKey && secim?.satir === si) setSecim({ ...secim, bit: j })
                          else setSecim({ satir: si, bas: j, bit: j })
                          surukle.current = true
                        }}
                        onMouseEnter={() => {
                          if (surukle.current && secim?.satir === si) setSecim({ ...secim, bit: j })
                        }}
                      >
                        <span className="token-metin">{tok}</span>
                        {etiketGoster && <span className="token-etiket">{s.etiketler[j]}</span>}
                      </span>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
        <p className="soluk kucuk not">Kurala göre temsilci sıraları etiketlenmez, bu yüzden seçilemez.</p>
      </section>
    </div>
  )
}
