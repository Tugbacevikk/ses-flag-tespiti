import { useEffect, useState } from 'react'
import { anlamOnizle, cumleDene, ipucuKapsam, ipucuOner, type AnlamOnizleme, type AnlamOrnegi, type CumleDeneme, type IpucuKapsam } from '../../api'
import { sureYaz } from '../../lib/flagler'
import { useGecikmeli, ipucuGruplari, odakIfadesi } from './ortak'

export function AnlamTanimi({ kod, tanim, ipucu, esik, acik, mesgul, cagriAc, onKaydet, onListeyeEkle, renk }: {
  kod: string; tanim: string; ipucu: string; esik: number | null; acik: boolean; mesgul: boolean
  cagriAc: (id: string, dosya: string) => void
  onKaydet: (t: string, i: string, e: number | null) => Promise<void>
  onListeyeEkle: (ifade: string) => Promise<void> | void
  renk: string
}) {
  const [metin, setMetin] = useState(tanim)
  const [ipuclari, setIpuclari] = useState(ipucu)
  const [esikDeger, setEsikDeger] = useState<number | null>(esik)
  const [onizleme, setOnizleme] = useState<AnlamOnizleme | null>(null)
  const [onizlenen, setOnizlenen] = useState('')
  const [bakiyor, setBakiyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)
  const [deneme, setDeneme] = useState('')
  const [oneriyor, setOneriyor] = useState(false)
  const [oneriBilgi, setOneriBilgi] = useState<string | null>(null)
  useEffect(() => setMetin(tanim), [tanim])
  useEffect(() => setIpuclari(ipucu), [ipucu])
  useEffect(() => setEsikDeger(esik), [esik])
  const degisti = metin.trim() !== tanim.trim() || ipuclari.trim() !== ipucu.trim() || esikDeger !== esik
  const durum = `${metin.trim()}|${ipuclari.trim()}|${esikDeger}`
  const gruplar = ipucuGruplari(ipuclari)

  const kapsam = useGecikmeli<IpucuKapsam>(`${kod}|${ipuclari}`, () => ipucuKapsam(kod, ipuclari), gruplar.length > 0)
  const dene = useGecikmeli<CumleDeneme>(`${kod}|${deneme}|${ipuclari}`, () => cumleDene(kod, deneme, ipuclari),
    deneme.trim().length >= 3)

  const adimlar = [
    { ad: 'Tanım', tamam: metin.trim().length >= 5, aciklama: 'Türü tek cümleyle tarif edin' },
    { ad: 'İpucu', tamam: gruplar.length > 0, aciklama: 'Modelin bakacağı cümleleri daraltır' },
    { ad: 'Önizle', tamam: !!onizleme && onizlenen === durum, aciklama: 'Mevcut çağrılarda ne bulunur?' },
    { ad: 'Kaydet', tamam: !!tanim && !degisti, aciklama: 'Yeni çağrılarda çalışır' },
  ]
  const siradaki = adimlar.findIndex((a) => !a.tamam)

  /** İpucu önerisi. Anlamdan bul açıksa dinamik: model ipucusuz olarak son çağrıların cümlelerine bakar, tanıma
   *  uyduğunu düşündüğü cümlelerde sık (ilgisizlerde seyrek) geçen kökler önerilir. Kapalıysa ya da model ilgili
   *  cümle bulamazsa kelime listesinden / tanımdan (statik) öneri. */
  async function oner() {
    setHata(null); setOneriBilgi(null)
    try {
      if (acik && metin.trim().length >= 5) {
        setOneriyor(true)
        const o = await anlamOnizle({ tur: kod, tanim: metin.trim(), esik: esikDeger ?? undefined, en_cok_cumle: 400 })
        const d = o.ipucu_onerisi
        if (d?.oneri) {
          setIpuclari(d.oneri)
          setOneriBilgi(`Son çağrılardan: model ${o.puanlanan} cümleye baktı, ${d.ilgili} tanesini tanıma yakın buldu; `
            + `öneri bunların ${d.kapsanan} tanesini kapsıyor, ilgisiz ${d.diger} cümlenin ${d.diger_uyan} tanesine uyuyor.`)
          return
        }
      }
      const o = await ipucuOner(kod, metin.trim() || undefined)
      if (o.oneri) {
        setIpuclari(o.oneri)
        setOneriBilgi(o.ifade_sayisi
          ? `Kelime listesinden (${o.ifade_sayisi} ifade).`
          : acik ? 'Çağrılarda tanıma yakın cümle bulunamadı; öneri tanımın kelimelerinden.' : 'Tanımın kelimelerinden.')
      } else setHata('Öneri için yukarıya bir tanım yazın ya da kelime listesine birkaç “aranacak” ifade ekleyin.')
    } catch (e) { setHata(e instanceof Error ? e.message : String(e)) } finally { setOneriyor(false) }
  }

  async function bak(e?: number | null) {
    if (metin.trim().length < 5) { setHata('Önce en az birkaç kelimelik bir tanım yazın.'); return }
    setBakiyor(true); setHata(null)
    try {
      const esikKullan = e === undefined ? esikDeger : e
      setOnizleme(await anlamOnizle({ tur: kod, tanim: metin.trim(), ipucu: ipuclari.trim() || undefined,
        esik: esikKullan ?? undefined }))
      setOnizlenen(`${metin.trim()}|${ipuclari.trim()}|${esikKullan}`)
    } catch (x) { setHata(x instanceof Error ? x.message : String(x)) } finally { setBakiyor(false) }
  }

  function esikSec(e: number) { setEsikDeger(e); void bak(e) }

  return (
    <div className="anlam-tanim" style={{ ['--renk' as string]: renk }}>
      <div className="anlam-ust">
        <div>
          <b>Anlamdan bul</b> <span className="soluk kucuk">(isteğe bağlı)</span>
          <p className="soluk kucuk">
            Listede yazmayan söyleyişleri de bulur. Kelime listesi önce çalışır; liste bulamadığı cümlelere model bakar.
            {!acik && <b> Sunucuda kapalı: yöneticinin ANLAM_MODELI ayarını açması gerekir.</b>}
          </p>
        </div>
        <ol className="adimlar" aria-label="Adımlar">
          {adimlar.map((a, i) => (
            <li key={a.ad} className={a.tamam ? 'tamam' : i === siradaki ? 'simdi' : ''} title={a.aciklama}>
              <span className="adim-no">{a.tamam ? '✓' : i + 1}</span>{a.ad}
            </li>
          ))}
        </ol>
      </div>

      <label htmlFor="anlam-tanim" className="alan-baslik">1 · Tanım</label>
      <textarea id="anlam-tanim" rows={2} maxLength={300} value={metin} disabled={mesgul}
        placeholder="ör. Müşteri başka bir firmaya ya da operatöre geçeceğini söylüyor"
        onChange={(e) => setMetin(e.target.value)} />

      <label htmlFor="anlam-ipucu" className="alan-baslik">2 · İpucu kelimeleri <span className="soluk kucuk">(isteğe bağlı)</span>
        <span className="soluk kucuk"> virgül = “ya da”, + = “ve”; 3+ harf ekli hâlini de bulur (“geç” → “geçeceğim”)</span>
      </label>
      <p className="soluk kucuk ipucu-ne-zaman">
        Hep belli kelimelerle söylenen türlerde (rakip firma: “başka” + “geç”) ipucu yanlış alarmı azaltır. Çok farklı
        söylenen türlerde (memnuniyet, teşekkür) <b>boş bırakın</b>: ipucu, kelimesi geçmeyen doğru cümleleri de eler
        (ölçümde bulunan memnuniyet cümleleri 32/40'tan 17/40'a düştü).
      </p>
      <div className="anlam-satir">
        <input id="anlam-ipucu" maxLength={500} value={ipuclari} disabled={mesgul}
          placeholder="ör. başka, rakip + geç, git, taşı"
          onChange={(e) => setIpuclari(e.target.value)} />
        <button className="mini" disabled={mesgul || oneriyor}
          title={acik ? 'Model son çağrılarda tanıma yakın cümleleri bulur, onlarda sık geçen kelimeleri önerir (düzeltebilirsiniz)'
            : 'Kelime listesindeki ifadelerden ya da tanımdan öneri (düzeltebilirsiniz)'}
          onClick={() => void oner()}>{oneriyor ? 'Çağrılara bakılıyor…' : 'İpucu öner'}</button>
      </div>
      {oneriBilgi && <p className="soluk kucuk">{oneriBilgi}</p>}
      {gruplar.length > 0 && (
        <div className="ipucu-gorsel" aria-label="İpucu nasıl okunuyor">
          <span className="soluk kucuk">Model yalnız şu cümlelere bakar:</span>
          {gruplar.map((g, i) => (
            <span key={i} className="ipucu-grup-kap">
              {i > 0 && <span className="ipucu-ve">VE</span>}
              <span className="ipucu-grup">
                {g.map((k, j) => (
                  <span key={j}>{j > 0 && <span className="ipucu-ya">ya da</span>}<span className="ipucu-kelime">{k}</span></span>
                ))}
              </span>
            </span>
          ))}
        </div>
      )}
      {kapsam && kapsam.ifade_sayisi > 0 && (
        <p className={`kucuk kapsam ${kapsam.kapsanan === kapsam.ifade_sayisi ? 'tam' : 'eksik'}`}>
          {kapsam.kapsanan === kapsam.ifade_sayisi
            ? <>✓ Listedeki {kapsam.ifade_sayisi} ifadenin hepsi bu ipucuna uyuyor.</>
            : <>Listedeki {kapsam.ifade_sayisi} ifadeden <b>{kapsam.kapsanan}</b> tanesi uyuyor. Uymayanların benzeri
              söyleyişlere model bakmaz:{' '}
              {kapsam.kapsanmayan.slice(0, 6).map((x) => <span key={x} className="cip mini-cip">{x}</span>)}
              {kapsam.kapsanmayan.length > 6 && <span className="soluk"> +{kapsam.kapsanmayan.length - 6}</span>}</>}
        </p>
      )}

      <div className="anlam-satir esik-satir">
        <span className="alan-baslik">3 · Eşik</span>
        <label className="kucuk onay-mini">
          <input type="checkbox" checked={esikDeger === null} disabled={mesgul}
            onChange={(e) => setEsikDeger(e.target.checked ? null : 0.85)} /> genel ayar
        </label>
        {esikDeger !== null && (
          <>
            <input type="range" min={0.5} max={0.99} step={0.01} value={esikDeger} disabled={mesgul}
              aria-label="Eşik" onChange={(e) => setEsikDeger(Number(e.target.value))} />
            <span className="esik-deger">%{Math.round(esikDeger * 100)}</span>
          </>
        )}
        <span className="soluk kucuk">yükselt: daha az, daha emin · düşür: daha çok, daha çok yanlış</span>
      </div>

      <div className="dugmeler">
        <button className="dugme ikincil" disabled={mesgul || bakiyor || !acik} onClick={() => void bak()}>
          {bakiyor ? 'Bakılıyor…' : onizleme && onizlenen !== durum ? 'Yeniden önizle' : 'Önizle'}</button>
        <button className="dugme" disabled={mesgul || !degisti}
          onClick={() => void onKaydet(metin.trim(), ipuclari.trim(), esikDeger)}>Kaydet</button>
        {tanim && <button className="dugme metin" disabled={mesgul} onClick={() => void onKaydet('', '', null)}>Tanımı kaldır</button>}
        {onizleme && onizlenen !== durum && !bakiyor && <span className="soluk kucuk">Ayar değişti, önizleme eski.</span>}
      </div>
      {bakiyor && <p className="soluk kucuk">Model ipucuna uyan cümlelerde çalışıyor; birkaç saniye sürebilir.</p>}
      {hata && <p className="hata kucuk">{hata}</p>}
      {onizleme && !bakiyor && (
        <AnlamOnizlemeSonucu o={onizleme} cagriAc={cagriAc} esikSec={esikSec} kaydedildiMi={!degisti}
          onListeyeEkle={onListeyeEkle} />
      )}

      <div className="cumle-dene">
        <label htmlFor="cumle-dene" className="alan-baslik">Bir cümle deneyin
          <span className="soluk kucuk"> bu tür bu cümlede nasıl bulunur? (anında, model çalışmaz)</span></label>
        <input id="cumle-dene" value={deneme} maxLength={400} placeholder="ör. ben artık başka bir operatöre geçiyorum"
          onChange={(e) => setDeneme(e.target.value)} />
        {dene && deneme.trim().length >= 3 && <DenemeSonucu d={dene} tanimVar={metin.trim().length >= 5} />}
      </div>
    </div>
  )
}

export function DenemeSonucu({ d, tanimVar }: { d: CumleDeneme; tanimVar: boolean }) {
  const liste = new Set(d.liste.flatMap((x) => Array.from({ length: x.bit - x.bas + 1 }, (_, i) => x.bas + i)))
  const haric = new Set(d.haric.flatMap((x) => Array.from({ length: x.bit - x.bas + 1 }, (_, i) => x.bas + i)))
  const ipucu = new Set(d.ipucu.uyan)
  let karar: [string, string]
  if (d.haric.length) karar = ['red', `Bulunmaz: hariç listesindeki “${d.haric[0].ifade}” geçiyor.`]
  else if (d.liste.length) karar = ['tamam', `Bulunur (kesin): kelime listesindeki “${d.liste[0].ifade}”. Model bakmaz.`]
  else if (!tanimVar) karar = ['bos', 'Bulunmaz: listede eşleşen ifade yok, anlamdan bul için tanım yazılmamış.']
  else if (d.ipucu.var && !d.ipucu.uyan.length)
    karar = ['bos', `Model bakmaz: ipucunun ${d.ipucu.eksik_gruplar.map((i) => `“${d.ipucu.gruplar[i].join(' / ')}”`).join(' ve ')} grubundan kelime yok.`]
  else karar = ['model', 'Listede yok; model bakar. Bulunup bulunmayacağını eşik ve tanım belirler (Önizle ile görün).']
  return (
    <div className="deneme-sonuc">
      <p className="deneme-cumle">
        {d.kelimeler.map((k, i) => (
          <span key={i} className={haric.has(i) ? 'k-haric' : liste.has(i) ? 'k-liste' : ipucu.has(i) ? 'k-ipucu' : ''}>
            {i > 0 && ' '}{k}
          </span>
        ))}
      </p>
      <p className={`deneme-karar ${karar[0]}`}>{karar[1]}</p>
      <p className="soluk kucuk deneme-anahtar">
        <span className="k-liste">liste</span> · <span className="k-ipucu">ipucu</span> · <span className="k-haric">hariç</span>
      </p>
    </div>
  )
}

export function AnlamOnizlemeSonucu({ o, cagriAc, esikSec, kaydedildiMi, onListeyeEkle }: {
  o: AnlamOnizleme; cagriAc: (id: string, dosya: string) => void; esikSec: (e: number) => void; kaydedildiMi: boolean
  onListeyeEkle: (ifade: string) => Promise<void> | void
}) {
  const bulunan = o.ornekler.filter((x) => x.bulunur)
  const yakin = o.ornekler.filter((x) => !x.bulunur)
  return (
    <div className="anlam-onizleme">
      <p className="kucuk">
        Son {o.taranan_cagri} çağrıda aranan konuşmacının {o.taranan_cumle} cümlesi · ipucuna uyan {o.ipucuna_uyan}
        {o.haric > 0 && ` (${o.haric}’i hariç listesi yüzünden atlandı)`} · eşik {o.esik} ile{' '}
        <b>{o.bulunan} cümle, {o.cagri} çağrı</b> bulunur.
        {o.kesildi && ` Süre için yalnız ilk ${o.puanlanan} cümleye bakıldı.`}
      </p>
      <div className="esik-grafik" aria-label="Eşiğe göre bulunacak cümle sayısı">
        <span className="soluk kucuk">Eşiğe göre bulunacak cümle (tıklayın):</span>
        <div className="esik-cubuklar">
          {(() => {
            const en = Math.max(1, ...Object.values(o.dagilim))
            return Object.entries(o.dagilim).map(([e, n]) => (
              <button key={e} className={`esik-cubuk${Number(e) === o.esik ? ' secili' : ''}`} onClick={() => esikSec(Number(e))}
                title={`Eşik ${e}: ${n} cümle — bu eşikle tekrar önizle`}>
                <span className="cubuk-say">{n}</span>
                <span className="cubuk" style={{ height: `${Math.max(4, (n / en) * 56)}px` }} />
                <span className="cubuk-ad">{e}</span>
              </button>
            ))
          })()}
        </div>
      </div>
      {bulunan.length > 0 && <OrnekListe baslik="Bulunacaklar (doğru mu?)" satirlar={bulunan} cagriAc={cagriAc}
        onListeyeEkle={onListeyeEkle} />}
      {yakin.length > 0 && <OrnekListe baslik="Eşiğin biraz altında kalanlar (kaçırılıyor mu? doğruysa listeye ekleyin)"
        satirlar={yakin} cagriAc={cagriAc} soluk onListeyeEkle={onListeyeEkle} />}
      {!kaydedildiMi && <p className="soluk kucuk">Beğendiyseniz Kaydet, sonra eski çağrılara uygulamak için Uygula.</p>}
    </div>
  )
}

/** Örnek cümlede ipucuna uyan kelimeler arasındaki parça: listeye eklenecek ifade önerisi (en çok 6 kelime). */

export function OrnekListe({ baslik, satirlar, cagriAc, soluk = false, onListeyeEkle }: {
  baslik: string; satirlar: AnlamOrnegi[]; cagriAc: (id: string, dosya: string) => void; soluk?: boolean
  onListeyeEkle?: (ifade: string) => Promise<void> | void
}) {
  return (
    <div className={soluk ? 'soluk' : undefined}>
      <h4 className="kucuk">{baslik}</h4>
      <ul className="anlam-ornekler">
        {satirlar.map((x, i) => (
          <li key={`${x.cagri_id}-${i}`}>
            <button className="metin-dugme" onClick={() => cagriAc(x.cagri_id, x.dosya)}
              title="Çağrıyı aç">{x.dosya} · {sureYaz(x.saniye ?? 0)}</button>{' '}
            <span className="olasilik">%{Math.round(x.olasilik * 100)}</span>{' '}
            “{x.cumle.split(' ').map((k, j) => (
              <span key={j}>{j > 0 && ' '}{x.odak.includes(j) ? <b>{k}</b> : k}</span>
            ))}”
            {onListeyeEkle && (
              <button className="mini ekle-mini" title={`“${odakIfadesi(x)}” aranacaklara eklensin (kesin bulunur)`}
                onClick={() => {
                  const ifade = window.prompt('Aranacak ifade olarak eklensin (düzeltebilirsiniz):', odakIfadesi(x))
                  if (ifade?.trim()) void onListeyeEkle(ifade.trim())
                }}>+ listeye</button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Bu türde kelime listesinden (özel türde tanımdan da) gelen flag'lerin geçtiği çağrılar (GET /api/ara?kaynak=…). */
