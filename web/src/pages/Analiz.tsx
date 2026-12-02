import { useEffect, useMemo, useRef, useState } from 'react'
import { analizEt, cagriSil, ornekAnaliz, yenidenFlagle, type IsDurumu } from '../api'
import { FLAG_BILGI, flagleriCikar, indir, sureYaz } from '../lib/flagler'
import { etiketlerdenSpanlar } from '../lib/bilou'
import { FLAG_TURLERI, type AnalizSonucu, type Flag, type FlagTuru } from '../types'

const KABUL = '.wav,.mp3,.m4a,.ogg,.flac,.webm,.opus,.amr,audio/*'
const KONUSMACI: Record<string, string> = { MUSTERI: 'Müşteri', TEMSILCI: 'Temsilci', BILINMIYOR: 'Konuşmacı' }

export default function Analiz() {
  const [dosya, setDosya] = useState<File | null>(null)
  const [sesUrl, setSesUrl] = useState<string | null>(null)
  const [sonuc, setSonuc] = useState<AnalizSonucu | null>(null)
  const [yukleniyor, setYukleniyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)
  const [durum, setDurum] = useState<IsDurumu['durum'] | null>(null)

  useEffect(() => () => { if (sesUrl) URL.revokeObjectURL(sesUrl) }, [sesUrl])

  async function baslat(f: File | null) {
    setHata(null)
    setDosya(f)
    setDurum(null)
    setSesUrl(f ? URL.createObjectURL(f) : null)
    setYukleniyor(true)
    try {
      // dosya yoksa örnek; dosya varsa HER ZAMAN gerçek analiz (backend yoksa hata, sahte sonuç yok)
      setSonuc(f ? await analizEt(f, setDurum) : await ornekAnaliz())
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    } finally {
      setYukleniyor(false)
    }
  }

  function sifirla() {
    setSonuc(null)
    setDosya(null)
    setSesUrl(null)
    setHata(null)
  }

  if (yukleniyor) {
    return (
      <div className="bos-durum">
        <div className="donen" aria-hidden />
        <p><strong>{dosya?.name ?? 'Örnek çağrı'}</strong> {dosya ? 'analiz ediliyor…' : 'yükleniyor…'}</p>
        {dosya && (
          <p className="soluk">
            {durum === 'sirada' ? 'Sırada bekliyor.' : durum === 'isleniyor' ? 'Ses metne çevriliyor, flag modeli çalışıyor.' : 'Yükleniyor.'}
          </p>
        )}
      </div>
    )
  }

  if (!sonuc) return <Yukleme onSec={baslat} hata={hata} />

  return <Sonuc sonuc={sonuc} sesUrl={sesUrl} onYeni={sifirla} onGuncelle={setSonuc} />
}

function Yukleme({ onSec, hata }: { onSec: (f: File | null) => void; hata: string | null }) {
  const [surukle, setSurukle] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  return (
    <div className="yukleme-sayfa">
      <div
        className={`birak-alani ${surukle ? 'aktif' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setSurukle(true) }}
        onDragLeave={() => setSurukle(false)}
        onDrop={(e) => {
          e.preventDefault()
          setSurukle(false)
          const f = e.dataTransfer.files[0]
          if (f) onSec(f)
        }}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === 'Enter' && input.current?.click()}
      >
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
          <path d="M12 3v12M7 8l5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <h2>Çağrı kaydını buraya bırak</h2>
        <p className="soluk">ya da seçmek için tıkla · WAV, MP3, M4A, OGG, FLAC</p>
        <input ref={input} type="file" accept={KABUL} hidden onChange={(e) => e.target.files?.[0] && onSec(e.target.files[0])} />
      </div>
      <div className="yukleme-alt">
        <button className="dugme ikincil" onClick={() => onSec(null)}>Örnek çağrıyla dene</button>
        <span className="soluk kucuk">Örnek, uydurma bir çağrıdır; gerçek analiz için dosya yükle.</span>
      </div>
      {hata && <div className="hata">{hata}</div>}
      <div className="adimlar">
        <div><span>1</span>Ses kanallara ayrılır ve metne çevrilir (mihu)</div>
        <div><span>2</span>Model her kelimeyi BILOU ile etiketler</div>
        <div><span>3</span>Şikâyet, iptal ve küfür zamanlarıyla listelenir</div>
      </div>
    </div>
  )
}

function Sonuc({ sonuc, sesUrl, onYeni, onGuncelle }: {
  sonuc: AnalizSonucu; sesUrl: string | null; onYeni: () => void; onGuncelle: (s: AnalizSonucu) => void
}) {
  const [flagMesaji, setFlagMesaji] = useState<string | null>(null)
  const [flagleniyor, setFlagleniyor] = useState(false)
  async function flagle() {
    if (!sonuc.cagriId) return
    setFlagleniyor(true)
    try {
      const { ozet, sonuc: yeni } = await yenidenFlagle(sonuc.cagriId)
      onGuncelle(yeni)
      setFlagMesaji(ozet.eski_model === ozet.yeni_model
        ? `Aynı model (${ozet.yeni_model}); değişiklik yok · ${ozet.sure_ms} ms`
        : `${ozet.eski_model} → ${ozet.yeni_model}: ${ozet.eklenen} flag eklendi, ${ozet.kalkan} kalktı · ${ozet.sure_ms} ms (ses yeniden çevrilmedi)`)
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
    } finally {
      setFlagleniyor(false)
    }
  }
  const [silOnay, setSilOnay] = useState(false)
  async function sil() {
    if (!sonuc.cagriId) return
    if (!silOnay) {
      setSilOnay(true) // ilk tıklama: onay iste (yanlışlıkla silinmesin)
      return
    }
    try {
      await cagriSil(sonuc.cagriId)
      onYeni()
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
      setSilOnay(false)
    }
  }
  const flagler = useMemo(() => flagleriCikar(sonuc), [sonuc])
  const [filtre, setFiltre] = useState<Set<FlagTuru>>(new Set(FLAG_TURLERI))
  const [zaman, setZaman] = useState(0)
  const [seciliFlag, setSeciliFlag] = useState<Flag | null>(null)
  const ses = useRef<HTMLAudioElement>(null)
  const siraRef = useRef<(HTMLDivElement | null)[]>([])

  const gorunen = flagler.filter((f) => filtre.has(f.tur))
  const sayilar = Object.fromEntries(FLAG_TURLERI.map((t) => [t, flagler.filter((f) => f.tur === t).length])) as Record<FlagTuru, number>

  function git(f: Flag) {
    setSeciliFlag(f)
    setZaman(f.bas)
    if (ses.current) {
      ses.current.currentTime = f.bas
      ses.current.play().catch(() => {})
    }
    siraRef.current[f.siraIndex]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  function saniyeyeGit(sn: number) {
    setZaman(sn)
    if (ses.current) ses.current.currentTime = sn
  }

  function filtreDegistir(t: FlagTuru) {
    setFiltre((eski) => {
      const yeni = new Set(eski)
      if (yeni.has(t) && yeni.size > 1) yeni.delete(t)
      else yeni.add(t)
      return yeni
    })
  }

  function jsonIndir() {
    const cikti = {
      dosya: sonuc.dosya,
      sure: sonuc.sure,
      flagler: flagler.map(({ tur, metin, bas, bit, siraIndex }) => ({
        tur, metin, baslangic: sureYaz(bas), bitis: sureYaz(bit), bas, bit, konusmaci: sonuc.siralar[siraIndex].konusmaci,
      })),
    }
    indir(sonuc.dosya.replace(/\.[^.]+$/, '') + '_flagler.json', JSON.stringify(cikti, null, 2))
  }

  return (
    <div className="sonuc">
      <div className="sonuc-ust">
        <div>
          <h2 className="dosya-adi">{sonuc.dosya}</h2>
          <p className="soluk kucuk">
            {sureYaz(sonuc.sure)} · {sonuc.siralar.length} konuşma sırası · {flagler.length} flag
            {sonuc.stt_motoru && ` · STT: ${sonuc.stt_motoru}`}
            {sonuc.model_surumu && sonuc.model_surumu !== 'yok' && ` · model: ${sonuc.model_surumu}`}
          </p>
          {flagMesaji && <p className="kucuk soluk" role="status">{flagMesaji}</p>}
          {sonuc.ornek && <p className="uyari">Bu bir ÖRNEK sonuçtur (uydurma çağrı), gerçek analiz değildir.</p>}
          {sonuc.model_surumu === 'yok' && (
            <p className="uyari">Flag modeli yüklü değil: metin gerçek, ama flag tespiti yapılmadı.</p>
          )}
          {!sonuc.ornek && sonuc.siralar.length === 0 && (
            <p className="uyari">Kayıtta konuşma bulunamadı ya da STT modeli yüklü değil.</p>
          )}
        </div>
        <div className="dugmeler">
          {sonuc.cagriId && (
            <button className="dugme ikincil" onClick={flagle} disabled={flagleniyor}
              title="Saklanmış metni şimdiki flag modeliyle yeniden etiketle; ses tekrar metne çevrilmez">
              {flagleniyor ? 'Flag\'leniyor…' : 'Yeniden flag\'le'}
            </button>
          )}
          <button className="dugme ikincil" onClick={jsonIndir}>JSON indir</button>
          {sonuc.cagriId && (
            <button className={`dugme ikincil${silOnay ? ' tehlike' : ''}`} onClick={sil} onBlur={() => setSilOnay(false)}
              title="KVKK silme talebi: ses, metin ve flag'ler sunucudan kalıcı olarak silinir">
              {silOnay ? 'Emin misin? Tekrar tıkla' : 'Çağrıyı sil'}
            </button>
          )}
          <button className="dugme" onClick={onYeni}>Yeni analiz</button>
        </div>
      </div>

      <div className="ozet">
        {FLAG_TURLERI.map((t) => (
          <button
            key={t}
            className={`ozet-kart ${filtre.has(t) ? '' : 'kapali'}`}
            style={{ '--renk': FLAG_BILGI[t].renk } as React.CSSProperties}
            onClick={() => filtreDegistir(t)}
            aria-pressed={filtre.has(t)}
          >
            <span className="ozet-sayi">{sayilar[t]}</span>
            <span className="ozet-ad">{FLAG_BILGI[t].ad}</span>
          </button>
        ))}
      </div>

      <div className="oynatici">
        {sesUrl ? (
          <audio ref={ses} src={sesUrl} controls onTimeUpdate={(e) => setZaman(e.currentTarget.currentTime)} />
        ) : (
          <p className="soluk kucuk">Örnek çağrıda ses yok. Zaman çizelgesine veya bir flag'e tıklayarak metinde gezebilirsin.</p>
        )}
        <ZamanCizelgesi sonuc={sonuc} flagler={gorunen} zaman={zaman} onGit={saniyeyeGit} onFlag={git} />
      </div>

      <div className="iki-sutun">
        <section className="transkript" aria-label="Transkript">
          {sonuc.siralar.map((s, i) => (
            <div
              key={i}
              ref={(el) => { siraRef.current[i] = el }}
              className={`sira ${s.konusmaci === 'TEMSILCI' ? 'temsilci' : 'musteri'} ${zaman >= s.bas && zaman <= s.bit ? 'calan' : ''}`}
            >
              <button className="sira-bas" onClick={() => saniyeyeGit(s.bas)}>
                <span className="konusmaci">{KONUSMACI[s.konusmaci] ?? s.konusmaci}</span>
                <span className="zaman">{sureYaz(s.bas)}</span>
              </button>
              <p className="sira-metin">
                {gruplar(s.kelimeler.map((k) => k.etiket)).map((g) => {
                  const kelimeler = s.kelimeler.slice(g.bas, g.bit + 1).map((k, n) => {
                    const j = g.bas + n
                    return (
                      <span key={j}>
                        {n > 0 && ' '}
                        <span
                          className={`kelime ${zaman >= k.bas && zaman < k.bit ? 'su-an' : ''}`}
                          onClick={() => saniyeyeGit(k.bas)}
                        >
                          {k.metin}
                        </span>
                      </span>
                    )
                  })
                  const goster = g.tur && filtre.has(g.tur) && s.konusmaci !== 'TEMSILCI'
                  if (!g.tur || !goster) return <span key={g.bas}>{kelimeler} </span>
                  const secili = seciliFlag?.siraIndex === i && seciliFlag.kelimeBas === g.bas
                  return (
                    <span key={g.bas}>
                      <mark
                        className={`flag ${secili ? 'secili' : ''}`}
                        style={{ '--renk': FLAG_BILGI[g.tur].renk } as React.CSSProperties}
                        title={FLAG_BILGI[g.tur].ad}
                      >
                        {kelimeler}
                        <sup className="flag-etiket">{FLAG_BILGI[g.tur].kisa}</sup>
                      </mark>{' '}
                    </span>
                  )
                })}
              </p>
            </div>
          ))}
        </section>

        <aside className="flag-liste" aria-label="Flag listesi">
          <h3>Flag'ler <span className="soluk">({gorunen.length})</span></h3>
          {gorunen.length === 0 && <p className="soluk kucuk">Bu filtrede flag yok.</p>}
          <ol>
            {gorunen.map((f, i) => (
              <li key={i}>
                <button
                  className={`flag-satir ${seciliFlag === f ? 'secili' : ''}`}
                  style={{ '--renk': FLAG_BILGI[f.tur].renk } as React.CSSProperties}
                  onClick={() => git(f)}
                >
                  <span className="flag-ust">
                    <span className="rozet">{FLAG_BILGI[f.tur].ad}</span>
                    <span className="zaman">{sureYaz(f.bas)}</span>
                  </span>
                  <span className="flag-metin">“{f.metin}”</span>
                </button>
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </div>
  )
}

function ZamanCizelgesi({ sonuc, flagler, zaman, onGit, onFlag }: {
  sonuc: AnalizSonucu
  flagler: Flag[]
  zaman: number
  onGit: (sn: number) => void
  onFlag: (f: Flag) => void
}) {
  const yuzde = (sn: number) => `${(sn / sonuc.sure) * 100}%`
  return (
    <div className="cizelge-kap">
      <div
        className="cizelge"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          onGit(((e.clientX - r.left) / r.width) * sonuc.sure)
        }}
        role="slider"
        aria-label="Zaman çizelgesi"
        aria-valuemin={0}
        aria-valuemax={sonuc.sure}
        aria-valuenow={Math.round(zaman)}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') onGit(Math.min(sonuc.sure, zaman + 5))
          if (e.key === 'ArrowLeft') onGit(Math.max(0, zaman - 5))
        }}
      >
        {sonuc.siralar.map((s, i) => (
          <div
            key={i}
            className={`cizelge-sira ${s.konusmaci === 'TEMSILCI' ? 'temsilci' : 'musteri'}`}
            style={{ left: yuzde(s.bas), width: yuzde(s.bit - s.bas) }}
          />
        ))}
        {flagler.map((f, i) => (
          <button
            key={i}
            className="cizelge-flag"
            style={{ left: yuzde(f.bas), width: `max(6px, ${yuzde(f.bit - f.bas)})`, '--renk': FLAG_BILGI[f.tur].renk } as React.CSSProperties}
            title={`${FLAG_BILGI[f.tur].ad} · ${sureYaz(f.bas)} · ${f.metin}`}
            onClick={(e) => { e.stopPropagation(); onFlag(f) }}
          />
        ))}
        <div className="cizelge-imlec" style={{ left: yuzde(zaman) }} />
      </div>
      <div className="cizelge-alt soluk kucuk">
        <span>00:00</span>
        <span className="lejant"><i className="musteri" />Müşteri <i className="temsilci" />Temsilci</span>
        <span>{sureYaz(sonuc.sure)}</span>
      </div>
    </div>
  )
}

/** Kelimeleri flag öbekleri ve aradaki düz parçalar olarak gruplar. */
function gruplar(etiketler: string[]): { tur: FlagTuru | null; bas: number; bit: number }[] {
  const sonuc: { tur: FlagTuru | null; bas: number; bit: number }[] = []
  let i = 0
  for (const sp of etiketlerdenSpanlar(etiketler)) {
    if (sp.bas > i) sonuc.push({ tur: null, bas: i, bit: sp.bas - 1 })
    sonuc.push(sp)
    i = sp.bit + 1
  }
  if (i < etiketler.length) sonuc.push({ tur: null, bas: i, bit: etiketler.length - 1 })
  return sonuc
}
