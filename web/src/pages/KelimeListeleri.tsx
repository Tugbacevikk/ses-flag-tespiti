import { useCallback, useEffect, useRef, useState } from 'react'
import {
  anlamOnizle, ayarlariGetir, ayarlariYukle, flagAra, flagTurleri, ipucuOner, yenidenFlagle, ifadeSayilari, ifadeSil, onizle, listeleriGetir, listeleriUygula, topluEkle, turEkle, turGuncelle, turSil, uygulamaDurumu,
  type AnlamOnizleme, type AnlamOrnegi, type AramaSonucu, type ListeIfadesi, type Onizleme, type TurBilgisi, type UygulamaDurumu,
} from '../api'
import { bilgi, OZEL_RENKLER, sureYaz } from '../lib/flagler'

const KIMDE_AD: Record<TurBilgisi['kimde'], string> = {
  MUSTERI: 'Müşteri sözünde', TEMSILCI: 'Temsilci sözünde', HEPSI: 'Müşteri ve temsilcide',
}

/** Türün rengi: kayıtlıysa arayüzün kullandığı renk (özel türde verilmemişse sıradaki), durdurulmuşsa soluk. */
function renkOf(t: TurBilgisi): string {
  return t.yerlesik || t.aktif ? (t.renk ?? bilgi(t.kod).renk) : (t.renk ?? 'var(--soluk)')
}

/**
 * Kelime listeleri: şirket modeli yeniden eğitmeden kendi kelimeleriyle flag ekler / kaldırır, kendi flag türünü
 * tanımlar (ör. "Rakip firma"). Değişiklik yeni analizlerde hemen geçerli; eski çağrılara "Uygula" ile.
 * Yazma yalnız yönetici rolüyle (diğer roller görür).
 */
export default function KelimeListeleri({ onDegisti, cagriAc, anlamAcik = false }: {
  onDegisti: () => void
  cagriAc: (id: string, dosya: string) => void
  anlamAcik?: boolean // sunucuda anlamdan bul (ANLAM_MODELI) açık mı
}) {
  const [turler, setTurler] = useState<TurBilgisi[] | null>(null)
  const [ifadeler, setIfadeler] = useState<ListeIfadesi[]>([])
  const [secili, setSecili] = useState('SIKAYET')
  const [hata, setHata] = useState<string | null>(null)
  const [mesgul, setMesgul] = useState(false)
  const [uygulama, setUygulama] = useState<UygulamaDurumu | null>(null)
  const [bilgiMesaji, setBilgiMesaji] = useState<string | null>(null)

  const yenile = useCallback(async () => {
    try {
      const [t, l] = await Promise.all([flagTurleri(), listeleriGetir()])
      setTurler(t)
      setIfadeler(l)
      setHata(null)
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    }
  }, [])

  useEffect(() => { void yenile(); void uygulamaDurumu().then(setUygulama).catch(() => {}) }, [yenile])

  // bilgi mesajı birkaç saniye sonra kaybolur
  useEffect(() => {
    if (!bilgiMesaji) return
    const t = setTimeout(() => setBilgiMesaji(null), 8000)
    return () => clearTimeout(t)
  }, [bilgiMesaji])

  // her ifadenin kayıtlı çağrılarda kaç yerde geçtiği (etiketteki sayı)
  const [sayilar, setSayilar] = useState<Record<string, { eslesme: number; cagri: number }>>({})
  const sayiAnahtari = `${secili}|${ifadeler.filter((x) => x.tur === secili).map((x) => x.id).join(',')}`
  useEffect(() => {
    let iptal = false
    ifadeSayilari(secili).then((x) => { if (!iptal) setSayilar(x.ifadeler) }).catch(() => {})
    return () => { iptal = true }
  }, [sayiAnahtari, secili])

  // uygulama sürerken durumu izle
  useEffect(() => {
    if (uygulama?.durum !== 'calisiyor') return
    const t = setInterval(() => { void uygulamaDurumu().then(setUygulama).catch(() => {}) }, 1500)
    return () => clearInterval(t)
  }, [uygulama?.durum])

  async function yap(is: () => Promise<unknown>, turlerDegisti = false) {
    setMesgul(true)
    setHata(null)
    setBilgiMesaji(null)
    try {
      await is()
      await yenile()
      if (turlerDegisti) onDegisti()
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    } finally {
      setMesgul(false)
    }
  }

  if (!turler) return hata ? <p className="hata">{hata}</p> : <p className="soluk kucuk">Listeler yükleniyor…</p>
  const tur = turler.find((t) => t.kod === secili) ?? turler[0]
  const renk = renkOf(tur)
  const ekle = (tip: ListeIfadesi['tip'], metin: string) => yap(async () => {
    const x = await topluEkle(tur.kod, tip, metin)
    const parca = [`${x.eklenen} ifade eklendi`]
    if (x.zaten_var) parca.push(`${x.zaten_var} zaten vardı`)
    if (x.gecersiz_sayi) parca.push(`${x.gecersiz_sayi} atlandı (2 harften kısa ya da 8 kelimeden uzun)`)
    setBilgiMesaji(`${tur.ad} · ${tip === 'ara' ? 'aranacak' : 'hariç'}: ${parca.join(' · ')}`)
  })
  const buTurun = ifadeler.filter((x) => x.tur === tur.kod)

  return (
    <div className="listeler-sayfa">
      <div className="listeler-aciklama kucuk">
        Modeli yeniden eğitmeden kendi kelimelerinizle flag ekleyin ya da yanlış alarmı kaldırın. Listeden gelen flag
        transkriptte <b>· liste</b> işaretiyle görünür. Şikâyet, iptal, küfür ve iade modelden gelmeye devam eder; liste
        modelin üstüne eklenir. Değişiklik yeni analizlerde hemen geçerli.
      </div>
      {hata && <p className="hata">{hata}</p>}
      {bilgiMesaji && <p className="bilgi-mesaji kucuk">{bilgiMesaji}</p>}

      <div className="listeler">
        <aside className="tur-liste" aria-label="Flag türleri">
          <h3>Flag türleri</h3>
          {turler.map((t) => {
            const r = renkOf(t)
            return (
              <button key={t.kod} className={`tur-oge${t.kod === tur.kod ? ' aktif' : ''}${t.aktif ? '' : ' pasif'}`}
                style={{ '--renk': r } as React.CSSProperties} onClick={() => setSecili(t.kod)}>
                <span className="tur-nokta" />
                <span className="tur-ad">{t.ad}</span>
                <span className="soluk kucuk">{t.ara + t.haric || ''}</span>
              </button>
            )
          })}
          <YeniTur mesgul={mesgul} onEkle={(ad, kimde, renk) => yap(async () => {
            const t = await turEkle({ ad, kimde, renk })
            setSecili(t.kod)
          }, true)} />
        </aside>

        <section className="liste-detay" style={{ '--renk': renk } as React.CSSProperties}>
          <div className="liste-baslik">
            <div>
              <h2><span className="tur-nokta" /> {tur.ad}</h2>
              <p className="soluk kucuk">
                {tur.yerlesik
                  ? 'Model bu türü kendisi buluyor; buraya eklediğiniz ifadeler modelin kaçırdığı yerlere eklenir.'
                  : `Özel tür (kod ${tur.kod}): ${tur.tanim && anlamAcik ? 'bu listeyle ve aşağıdaki tanımla' : 'yalnız bu listeyle'} bulunur. ${KIMDE_AD[tur.kimde]} aranır.`}
              </p>
            </div>
            {!tur.yerlesik && (
              <div className="dugmeler">
                <select className="mini" value={tur.kimde} disabled={mesgul} aria-label="Nerede aransın"
                  onChange={(e) => yap(() => turGuncelle(tur.kod, { kimde: e.target.value as TurBilgisi['kimde'] }), true)}>
                  {Object.entries(KIMDE_AD).map(([k, ad]) => <option key={k} value={k}>{ad}</option>)}
                </select>
                <input type="color" className="renk-sec" value={renk.startsWith('#') ? renk : '#7c3aed'} disabled={mesgul}
                  aria-label="Renk" onChange={(e) => yap(() => turGuncelle(tur.kod, { renk: e.target.value }), true)} />
                <button className="mini" disabled={mesgul}
                  onClick={() => yap(() => turGuncelle(tur.kod, { aktif: !tur.aktif }), true)}>
                  {tur.aktif ? 'Durdur' : 'Etkinleştir'}
                </button>
                <button className="mini tehlike" disabled={mesgul} onClick={() => {
                  if (window.confirm(`"${tur.ad}" türü ve listeleri silinsin mi? Eski çağrılardaki flag'leri "Eski çağrılara uygula" ile kalkar.`)) {
                    void yap(async () => { await turSil(tur.kod); setSecili('SIKAYET') }, true)
                  }
                }}>Sil</button>
              </div>
            )}
          </div>

          {!tur.yerlesik && (
            <AnlamTanimi key={tur.kod} kod={tur.kod} tanim={tur.tanim ?? ''} ipucu={tur.ipucu ?? ''}
              esik={tur.anlam_esik ?? null} acik={anlamAcik} mesgul={mesgul} cagriAc={cagriAc}
              onKaydet={(t, i, e) => yap(() => turGuncelle(tur.kod, { tanim: t, ipucu: i, anlam_esik: e ?? 0 }), true)} />
          )}

          <div className="liste-iki">
            <IfadeListesi baslik="Aranacak ifadeler" aciklama="Geçerse bu türde flag eklenir."
              ornek={tur.yerlesik ? 'ör. aboneliğimi dondurun' : 'ör. X firması daha ucuz'}
              tur={tur.kod} sayilar={sayilar} cagriAc={cagriAc}
              ifadeler={buTurun.filter((x) => x.tip === 'ara')} mesgul={mesgul}
              onEkle={(m) => ekle('ara', m)} onSil={(id) => yap(() => ifadeSil(id))} />
            <IfadeListesi baslik="Hariç tutulacaklar" aciklama="Geçerse bu türdeki flag kaldırılır (modelden gelse de)."
              ornek={tur.kod === 'KUFUR' ? 'ör. ürün adınız' : 'ör. iptal etmeyin'}
              tur={tur.kod} sayilar={sayilar} cagriAc={cagriAc}
              ifadeler={buTurun.filter((x) => x.tip === 'haric')} mesgul={mesgul}
              onEkle={(m) => ekle('haric', m)} onSil={(id) => yap(() => ifadeSil(id))} />
          </div>

          <ListeCagrilari tur={tur.kod} cagriAc={cagriAc} anlamDahil={!tur.yerlesik}
            yenile={`${buTurun.length}|${uygulama?.durum ?? ''}|${uygulama?.yapilan ?? ''}`} />

          <p className="soluk kucuk">
            Eşleşme: büyük/küçük harf ve Türkçe harfler fark etmez. 4 harf ve uzun kelimeler ekli hâliyle de
            eşleşir (“kampanya” → “kampanyanız”), kısa kelimeler tam eşleşir. Çok kelimeli ifadede kelimeler art
            arda gelmeli. Listede olmayan farklı söyleyişler için özel türe bir tanım yazın (anlamdan bul açıksa),
            yerleşik türlerde ise model eğitimi gerekir.
          </p>
        </section>
      </div>

      <div className="uygula-kutu">
        <div>
          <b>Eski çağrılara uygula</b>
          <p className="soluk kucuk">
            Güncel listeler bitmiş çağrılara yeniden uygulanır (ses yeniden işlenmez). İnsan incelemesi ya da
            düzeltmesi olan çağrılara dokunulmaz.
          </p>
          {uygulama && uygulama.durum !== 'hic' && (
            <p className="kucuk">
              {uygulama.durum === 'calisiyor' && (
                <progress className="uygula-cubuk" value={uygulama.yapilan ?? 0} max={uygulama.toplam || 1} />
              )}
              {uygulama.durum === 'calisiyor' ? `Uygulanıyor: ${uygulama.yapilan} / ${uygulama.toplam} çağrı`
                : uygulama.durum === 'hata' ? `Durdu: ${uygulama.mesaj ?? ''}`
                  : `Son uygulama: ${uygulama.toplam} çağrı · ${uygulama.eklenen} flag eklendi · ${uygulama.kalkan} kalktı`}
              {uygulama.hata ? ` · ${uygulama.hata} hata` : ''}
            </p>
          )}
          {!!uygulama?.atlananlar?.length && <AtlananCagrilar cagrilar={uygulama.atlananlar} cagriAc={cagriAc} />}
        </div>
        <button className="dugme" disabled={mesgul || uygulama?.durum === 'calisiyor'}
          onClick={() => yap(async () => setUygulama(await listeleriUygula()))}>
          {uygulama?.durum === 'calisiyor' ? 'Uygulanıyor…' : 'Uygula'}
        </button>
      </div>

      <AyarTasima mesgul={mesgul} yap={yap} bilgi={setBilgiMesaji} />
    </div>
  )
}

/** Ayarları dosyaya indir / dosyadan yükle: test sunucusunda hazırlanan türleri ve listeleri canlıya taşımak için. */
function AyarTasima({ mesgul, yap, bilgi }: {
  mesgul: boolean
  yap: (is: () => Promise<unknown>, turlerDegisti?: boolean) => Promise<void>
  bilgi: (m: string | null) => void
}) {
  const [mod, setMod] = useState<'birlestir' | 'degistir'>('birlestir')
  const dosyaRef = useRef<HTMLInputElement>(null)

  async function indir() {
    const veri = await ayarlariGetir()
    const url = URL.createObjectURL(new Blob([JSON.stringify(veri, null, 1)], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `ses-flag-ayarlar-${new Date().toISOString().slice(0, 10)}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  async function yukle(dosya: File) {
    const veri = JSON.parse(await dosya.text())
    if (mod === 'degistir' && !window.confirm('Bütün özel türler ve bütün kelime listeleri silinip dosyadaki hâl kurulacak. Devam?')) return
    const s = await ayarlariYukle(veri, mod)
    bilgi(`Ayarlar yüklendi: ${s.tur_eklenen} tür eklendi, ${s.tur_guncellenen} güncellendi · ${s.ifade_eklenen} ifade eklendi`
      + (s.ifade_atlanan ? `, ${s.ifade_atlanan} zaten vardı` : '')
      + (mod === 'degistir' ? ` · önce ${s.silinen_tur} tür, ${s.silinen_ifade} ifade silindi` : '')
      + '. Eski çağrılar için "Uygula".')
  }

  return (
    <div className="uygula-kutu">
      <div>
        <b>Ayarları taşı</b>
        <p className="soluk kucuk">
          Özel flag türleri, anlamdan bul ayarları ve bütün kelime listeleri tek dosyada. Test sunucusunda hazırlayıp
          canlıya yükleyin ya da yedek olarak saklayın.
        </p>
        <label className="kucuk">
          Yüklerken{' '}
          <select value={mod} onChange={(e) => setMod(e.target.value as 'birlestir' | 'degistir')}>
            <option value="birlestir">birleştir (var olanlar kalır)</option>
            <option value="degistir">değiştir (önce hepsi silinir)</option>
          </select>
        </label>
      </div>
      <div className="ayar-dugmeler">
        <button className="dugme ikincil" disabled={mesgul} onClick={() => yap(indir)}>Ayarları indir</button>
        <button className="dugme" disabled={mesgul} onClick={() => dosyaRef.current?.click()}>Ayarları yükle</button>
        <input ref={dosyaRef} type="file" accept="application/json,.json" hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void yap(() => yukle(f), true)
          }} />
      </div>
    </div>
  )
}

/** Uygula'nın dokunmadığı incelenmiş çağrılar: tek tek açılır ya da yeniden flag'lenir (incelemeler korunur). */
function AtlananCagrilar({ cagrilar, cagriAc }: {
  cagrilar: { cagri_id: string; dosya: string }[]; cagriAc: (id: string, dosya: string) => void
}) {
  const [sonuc, setSonuc] = useState<Record<string, string>>({})
  async function flagle(id: string) {
    setSonuc((x) => ({ ...x, [id]: '…' }))
    try {
      const { ozet } = await yenidenFlagle(id)
      setSonuc((x) => ({ ...x, [id]: `${ozet.eklenen} eklendi, ${ozet.kalkan} kalktı` }))
    } catch (e) {
      setSonuc((x) => ({ ...x, [id]: e instanceof Error ? e.message : String(e) }))
    }
  }
  return (
    <details className="atlananlar kucuk">
      <summary>{cagrilar.length} incelenmiş çağrı atlandı — göster</summary>
      <p className="soluk">
        Bunlarda biri ✓ / ✗ ya da düzeltme yapmış; toplu işlem onlara dokunmaz. Listeyi bu çağrılara da uygulamak
        istersen tek tek “Yeniden flag'le”ye bas: insan düzeltmeleri korunur, yalnız liste flag'leri güncellenir.
      </p>
      <ul>
        {cagrilar.map((c) => (
          <li key={c.cagri_id}>
            <button className="metin-dugme" onClick={() => cagriAc(c.cagri_id, c.dosya)} title="Çağrıyı aç">{c.dosya}</button>
            <button className="mini" disabled={sonuc[c.cagri_id] === '…'} onClick={() => void flagle(c.cagri_id)}>Yeniden flag'le</button>
            {sonuc[c.cagri_id] && <span className="soluk">{sonuc[c.cagri_id]}</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Özel türün anlam tanımı: doluysa (ve sunucuda açıksa) listede olmayan söyleyişler de anlamdan bulunur (K-031). */
function AnlamTanimi({ kod, tanim, ipucu, esik, acik, mesgul, cagriAc, onKaydet }: {
  kod: string; tanim: string; ipucu: string; esik: number | null; acik: boolean; mesgul: boolean
  cagriAc: (id: string, dosya: string) => void
  onKaydet: (t: string, i: string, e: number | null) => Promise<void>
}) {
  const [metin, setMetin] = useState(tanim)
  const [ipuclari, setIpuclari] = useState(ipucu)
  const [esikDeger, setEsikDeger] = useState<number | null>(esik)
  const [onizleme, setOnizleme] = useState<AnlamOnizleme | null>(null)
  const [bakiyor, setBakiyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)
  useEffect(() => setMetin(tanim), [tanim])
  useEffect(() => setIpuclari(ipucu), [ipucu])
  useEffect(() => setEsikDeger(esik), [esik])
  const degisti = metin.trim() !== tanim.trim() || ipuclari.trim() !== ipucu.trim() || esikDeger !== esik

  async function oner() {
    setHata(null)
    try {
      const o = await ipucuOner(kod)
      if (o.oneri) {
        setIpuclari(o.oneri)
        if (o.ifade_sayisi && o.kapsanan !== undefined && o.kapsanan < o.ifade_sayisi)
          setHata(`Öneri listedeki ${o.ifade_sayisi} ifadeden ${o.kapsanan} tanesine uyuyor; kalanlar çok genel kelimelerden oluşuyor. Gerekirse ipucuna kendiniz ekleyin.`)
      } else setHata('Öneri için önce kelime listesine birkaç “aranacak” ifade ya da bir tanım ekleyin.')
    } catch (e) { setHata(e instanceof Error ? e.message : String(e)) }
  }

  async function bak(e?: number | null) {
    if (metin.trim().length < 5) { setHata('Önce en az birkaç kelimelik bir tanım yazın.'); return }
    setBakiyor(true); setHata(null)
    try {
      const esikKullan = e === undefined ? esikDeger : e
      setOnizleme(await anlamOnizle({ tur: kod, tanim: metin.trim(), ipucu: ipuclari.trim() || undefined,
        esik: esikKullan ?? undefined }))
    } catch (x) { setHata(x instanceof Error ? x.message : String(x)) } finally { setBakiyor(false) }
  }

  function esikSec(e: number) { setEsikDeger(e); void bak(e) }

  return (
    <div className="anlam-tanim">
      <label htmlFor="anlam-tanim"><b>Anlamdan bul</b> <span className="soluk kucuk">(isteğe bağlı)</span></label>
      <p className="soluk kucuk">
        Bu türü tek cümleyle tarif edin; sistem listede yazmayan söyleyişleri de bulur. Kaydetmeden önce
        <b> Önizle</b> ile mevcut çağrılarda neleri bulacağına bakın; yanlış olanları ipucunu daraltarak ya da eşiği
        yükselterek eleyin. Bulunanlar “anlam” etiketiyle gösterilir.
        {!acik && <b> Sunucuda kapalı: yöneticinin ANLAM_MODELI ayarını açması gerekir (README).</b>}
      </p>
      <textarea id="anlam-tanim" rows={2} maxLength={300} value={metin} disabled={mesgul}
        placeholder="ör. Müşteri başka bir firmaya ya da operatöre geçmekten söz ediyor"
        onChange={(e) => setMetin(e.target.value)} />
      <label htmlFor="anlam-ipucu" className="kucuk">
        İpucu kelimeleri <span className="soluk">(önerilir): virgülle seçenekler, “+” ile gruplar; her gruptan en az
          biri geçen cümlede aranır ve flag o kelimelerin olduğu yere konur. 3+ harf ekli hâlini de bulur
          (“geç” → “geçeceğim”). Ör. “başka, rakip + geç, git”: “başka” tek başına yetmez, “geç-/git-” de gerekir.</span>
      </label>
      <div className="anlam-satir">
        <input id="anlam-ipucu" maxLength={500} value={ipuclari} disabled={mesgul}
          placeholder="ör. başka, rakip, rakib, diğer, öbür, öteki + geç, git, gid, taşı, ayrıl, vazgeç, çalış"
          onChange={(e) => setIpuclari(e.target.value)} />
        <button className="mini" disabled={mesgul} title="Kelime listesindeki ifadelerden öneri (düzeltebilirsiniz)"
          onClick={() => void oner()}>İpucu öner</button>
      </div>
      <div className="anlam-satir">
        <label htmlFor="anlam-esik" className="kucuk">Eşik</label>
        <select id="anlam-esik" value={esikDeger ?? ''} disabled={mesgul}
          onChange={(e) => setEsikDeger(e.target.value ? Number(e.target.value) : null)}>
          <option value="">genel (sunucu ayarı)</option>
          {[0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95].map((e) => <option key={e} value={e}>{e}</option>)}
        </select>
        <span className="soluk kucuk">yükseltince daha az ama daha emin bulur</span>
      </div>
      <div className="dugmeler">
        <button className="mini" disabled={mesgul || bakiyor || !acik} onClick={() => void bak()}>
          {bakiyor ? 'Bakılıyor…' : 'Önizle'}</button>
        <button className="mini" disabled={mesgul || !degisti}
          onClick={() => void onKaydet(metin.trim(), ipuclari.trim(), esikDeger)}>Kaydet</button>
        {tanim && <button className="mini" disabled={mesgul} onClick={() => void onKaydet('', '', null)}>Tanımı kaldır</button>}
      </div>
      {bakiyor && <p className="soluk kucuk">Model ipucuna uyan cümlelerde çalışıyor; birkaç saniye sürebilir.</p>}
      {hata && <p className="hata kucuk">{hata}</p>}
      {onizleme && !bakiyor && (
        <AnlamOnizlemeSonucu o={onizleme} cagriAc={cagriAc} esikSec={esikSec} kaydedildiMi={!degisti} />
      )}
    </div>
  )
}

function AnlamOnizlemeSonucu({ o, cagriAc, esikSec, kaydedildiMi }: {
  o: AnlamOnizleme; cagriAc: (id: string, dosya: string) => void; esikSec: (e: number) => void; kaydedildiMi: boolean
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
      <p className="kucuk">
        Eşiğe göre bulunacak cümle:{' '}
        {Object.entries(o.dagilim).map(([e, n]) => (
          <button key={e} className={`mini cip${Number(e) === o.esik ? ' secili' : ''}`} onClick={() => esikSec(Number(e))}
            title="Bu eşikle tekrar önizle">{e}: {n}</button>
        ))}
      </p>
      {bulunan.length > 0 && <OrnekListe baslik="Bulunacaklar (doğru mu?)" satirlar={bulunan} cagriAc={cagriAc} />}
      {yakin.length > 0 && <OrnekListe baslik="Eşiğin biraz altında kalanlar (kaçırılıyor mu?)" satirlar={yakin}
        cagriAc={cagriAc} soluk />}
      {!kaydedildiMi && <p className="soluk kucuk">Beğendiyseniz Kaydet, sonra eski çağrılara uygulamak için Uygula.</p>}
    </div>
  )
}

function OrnekListe({ baslik, satirlar, cagriAc, soluk = false }: {
  baslik: string; satirlar: AnlamOrnegi[]; cagriAc: (id: string, dosya: string) => void; soluk?: boolean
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
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Bu türde kelime listesinden (özel türde tanımdan da) gelen flag'lerin geçtiği çağrılar (GET /api/ara?kaynak=…). */
function ListeCagrilari({ tur, cagriAc, yenile, anlamDahil = false }: {
  tur: string; cagriAc: (id: string, dosya: string) => void; yenile: string; anlamDahil?: boolean
}) {
  const [veri, setVeri] = useState<{ toplam: number; satirlar: AramaSonucu[] } | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  useEffect(() => {
    let iptal = false
    const kaynaklar: ('liste' | 'anlam')[] = anlamDahil ? ['liste', 'anlam'] : ['liste']
    Promise.all(kaynaklar.map((k) => flagAra({ turler: [tur], kaynak: k, boyut: 500 })))
      .then((cs) => {
        if (iptal) return
        const satirlar = cs.flatMap((c) => c.sonuclar).sort((a, b) => b.tarih.localeCompare(a.tarih) || a.bas - b.bas)
        setVeri({ toplam: cs.reduce((t, c) => t + c.toplam, 0), satirlar })
        setHata(null)
      })
      .catch((e) => { if (!iptal) setHata(e instanceof Error ? e.message : String(e)) })
    return () => { iptal = true }
  }, [tur, yenile, anlamDahil])

  if (hata) return <p className="hata kucuk">{hata}</p>
  if (!veri) return null
  // çağrı başına topla (en yeni çağrı önce gelir)
  const cagrilar: { id: string; dosya: string; tarih: string; flagler: AramaSonucu[] }[] = []
  for (const f of veri.satirlar) {
    const c = cagrilar.find((x) => x.id === f.cagri_id)
    if (c) c.flagler.push(f)
    else cagrilar.push({ id: f.cagri_id, dosya: f.dosya, tarih: f.tarih, flagler: [f] })
  }
  return (
    <div className="liste-cagrilari">
      <h4>
        {anlamDahil ? 'Bu listeden ya da tanımdan' : 'Bu listeden'} flag'lenen çağrılar{' '}
        <span className="soluk kucuk">({cagrilar.length} çağrı · {veri.toplam} flag{veri.toplam > veri.satirlar.length ? `, ilk ${veri.satirlar.length} gösteriliyor` : ''})</span>
      </h4>
      {!cagrilar.length ? (
        <p className="soluk kucuk">
          Henüz yok. Yeni analizlerde kendiliğinden bulunur; eski çağrılar için aşağıdaki “Uygula”ya bas.
        </p>
      ) : (
        <table className="arama-tablo kucuk">
          <thead><tr><th>Çağrı</th><th>Tarih</th><th>Flag</th><th>Geçen ifadeler</th></tr></thead>
          <tbody>
            {cagrilar.map((c) => (
              <tr key={c.id} onClick={() => cagriAc(c.id, c.dosya)} title="Çağrıyı aç">
                <td>{c.dosya}</td>
                <td>{new Date(c.tarih).toLocaleDateString('tr-TR')}</td>
                <td>{c.flagler.length}</td>
                <td>
                  {c.flagler.slice(0, 3).map((f) => (
                    <span key={f.flag_id} className="liste-ornek">
                      “{f.metin}” <span className="soluk">{f.konusmaci === 'TEMSILCI' ? 'temsilci' : 'müşteri'} · {sureYaz(f.bas)}{f.kaynak === 'anlam' ? ' · anlam' : ''}</span>
                    </span>
                  ))}
                  {c.flagler.length > 3 && <span className="soluk"> +{c.flagler.length - 3}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function IfadeListesi({ baslik, aciklama, ornek, ifadeler, mesgul, onEkle, onSil, tur, sayilar, cagriAc }: {
  baslik: string; aciklama: string; ornek: string; ifadeler: ListeIfadesi[]; mesgul: boolean
  onEkle: (metin: string) => Promise<unknown>; onSil: (id: number) => void
  tur: string; sayilar: Record<string, { eslesme: number; cagri: number }>; cagriAc: (id: string, dosya: string) => void
}) {
  const [metin, setMetin] = useState('')
  // yazarken canlı önizleme: ifade kayıtlı çağrılarda nerede geçiyor (virgüllü çoklu girişte yok)
  const [onizleme, setOnizleme] = useState<Onizleme | null>(null)
  const [bakiliyor, setBakiliyor] = useState(false)
  const aranan = metin.trim()
  const onizlenir = aranan.length >= 3 && !/[,;\n]/.test(aranan)
  useEffect(() => {
    if (!onizlenir) { setOnizleme(null); return }
    let iptal = false
    setBakiliyor(true)
    const t = setTimeout(() => {
      onizle(tur, aranan).then((x) => { if (!iptal) setOnizleme(x) }).catch(() => { if (!iptal) setOnizleme(null) })
        .finally(() => { if (!iptal) setBakiliyor(false) })
    }, 400)
    return () => { iptal = true; clearTimeout(t) }
  }, [aranan, onizlenir, tur])
  return (
    <div className="ifade-liste">
      <h4>{baslik} <span className="soluk kucuk">({ifadeler.length})</span></h4>
      <p className="soluk kucuk">{aciklama}</p>
      <form className="ifade-form" onSubmit={(e) => {
        e.preventDefault()
        if (metin.trim().length < 2) return
        // virgülle birden çok ifade yazılabilir; sunucu ayırır, var olanları atlar
        void onEkle(metin).then(() => setMetin(''))
      }}>
        <input value={metin} onChange={(e) => setMetin(e.target.value)} placeholder={ornek} disabled={mesgul}
          aria-label={`${baslik}: yeni ifade`} />
        <button className="dugme" type="submit" disabled={mesgul || metin.trim().length < 2}>Ekle</button>
      </form>
      {onizlenir && (
        <div className="onizleme kucuk" aria-live="polite">
          {bakiliyor && !onizleme ? <span className="soluk">Kayıtlı çağrılarda aranıyor…</span>
            : onizleme && (onizleme.eslesme === 0 ? (
              <span className="soluk">Son {onizleme.taranan_cagri} çağrıda geçmiyor (yeni çağrılarda yine aranır).</span>
            ) : (
              <>
                <b>{onizleme.cagri} çağrıda {onizleme.eslesme} kez geçiyor</b>
                <span className="soluk"> · son {onizleme.taranan_cagri} çağrı tarandı</span>
                <ul>
                  {onizleme.ornekler.map((o, i) => (
                    <li key={i} onClick={() => cagriAc(o.cagri_id, o.dosya)} title={`${o.dosya} · çağrıyı aç`}>
                      <span className="soluk">{o.konusmaci === 'TEMSILCI' ? 'Temsilci' : 'Müşteri'}:</span>{' '}
                      {o.bas_kesik && '… '}{o.once} <mark>{o.eslesen}</mark> {o.sonra}
                    </li>
                  ))}
                </ul>
              </>
            ))}
        </div>
      )}
      <label className={`dosya-yukle kucuk${mesgul ? ' pasif' : ''}`}>
        Dosyadan yükle (.txt / .csv, her satıra bir ifade)
        <input type="file" accept=".txt,.csv,text/plain" disabled={mesgul} onChange={(e) => {
          const dosya = e.target.files?.[0]
          e.target.value = '' // aynı dosya tekrar seçilebilsin
          if (dosya) void dosya.text().then((t) => onEkle(t))
        }} />
      </label>
      <ul className="ifade-cipler">
        {ifadeler.map((x) => (
          <li key={x.id} className={`ifade-cip${sayilar[x.id]?.eslesme === 0 ? ' bulunmadi' : ''}`}
            title={[sayilar[x.id] ? (sayilar[x.id].eslesme ? `${sayilar[x.id].cagri} çağrıda ${sayilar[x.id].eslesme} kez geçiyor` : 'kayıtlı çağrılarda hiç geçmiyor') : '',
              x.ekleyen ? `ekleyen: ${x.ekleyen}` : ''].filter(Boolean).join(' · ') || undefined}>
            {x.ifade}
            {sayilar[x.id] && <span className="cip-sayi">{sayilar[x.id].eslesme}</span>}
            <button className="cip-sil" disabled={mesgul} aria-label={`${x.ifade} sil`} onClick={() => onSil(x.id)}>×</button>
          </li>
        ))}
        {!ifadeler.length && <li className="soluk kucuk">Henüz ifade yok.</li>}
      </ul>
    </div>
  )
}

function YeniTur({ mesgul, onEkle }: {
  mesgul: boolean; onEkle: (ad: string, kimde: TurBilgisi['kimde'], renk: string) => Promise<void>
}) {
  const [ad, setAd] = useState('')
  const [kimde, setKimde] = useState<TurBilgisi['kimde']>('MUSTERI')
  const [renk, setRenk] = useState(OZEL_RENKLER[0])
  return (
    <form className="yeni-tur" onSubmit={(e) => {
      e.preventDefault()
      if (ad.trim().length >= 2) void onEkle(ad.trim(), kimde, renk).then(() => setAd(''))
    }}>
      <h4>Yeni flag türü</h4>
      <input value={ad} onChange={(e) => setAd(e.target.value)} placeholder="ör. Rakip firma" maxLength={40}
        disabled={mesgul} aria-label="Yeni tür adı" />
      <div className="dugmeler">
        <select className="mini" value={kimde} onChange={(e) => setKimde(e.target.value as TurBilgisi['kimde'])}
          aria-label="Nerede aransın">
          {Object.entries(KIMDE_AD).map(([k, a]) => <option key={k} value={k}>{a}</option>)}
        </select>
        <input type="color" className="renk-sec" value={renk} onChange={(e) => setRenk(e.target.value)} aria-label="Renk" />
        <button className="dugme" type="submit" disabled={mesgul || ad.trim().length < 2}>Ekle</button>
      </div>
    </form>
  )
}
