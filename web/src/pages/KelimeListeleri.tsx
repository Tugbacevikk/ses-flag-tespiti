import { useCallback, useEffect, useState } from 'react'
import { flagTurleri, ifadeSayilari, ifadeSil, listeleriGetir, listeleriUygula, topluEkle, turEkle, turGuncelle, turSil, uygulamaDurumu, type ListeIfadesi, type TurBilgisi, type UygulamaDurumu } from '../api'
import { Yardim } from '../lib/bildirim'
import { KIMDE_AD, renkOf } from './kelime-listeleri/ortak'
import { AtlananCagrilar, ListeCagrilari } from './kelime-listeleri/ListeCagrilari'
import { AnlamTanimi } from './kelime-listeleri/AnlamTanimi'
import { IfadeListesi } from './kelime-listeleri/IfadeListesi'
import { YeniTur } from './kelime-listeleri/YeniTur'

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
      <header className="sayfa-baslik">
        <div>
          <h1>Kelime listeleri</h1>
          <p className="soluk">
            Modeli yeniden eğitmeden kendi kelimelerinizle flag ekleyin ya da yanlış alarmı kaldırın. Listeden gelen flag
            transkriptte <b>· liste</b> işaretiyle görünür; liste modelin bulduklarının üstüne eklenir. Değişiklik yeni
            analizlerde hemen geçerli.
          </p>
        </div>
      </header>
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
            <div className="celisen" role="group" aria-label="Çelişen türler">
              <span className="alan-baslik">Aynı sözde şunlar varsa flag'leme
                <Yardim>
                  Örnek: <b>Teşekkür</b> için <b>Şikâyet</b> seçilirse “çok teşekkürler, üç gündür internetim yok” gibi
                  alaycı cümleler Teşekkür sayılmaz. Ölçümde alaycı teşekkürlerin çoğunda model ayrıca Şikâyet buluyor.
                </Yardim>
              </span>
              <div className="celisen-secenekler">
                {turler.filter((t) => t.kod !== tur.kod).map((t) => {
                  const secili = (tur.celisen ?? []).includes(t.kod)
                  return (
                    <label key={t.kod} className={`celisen-secenek${secili ? ' secili' : ''}`}
                      style={{ '--renk': renkOf(t) } as React.CSSProperties}>
                      <input type="checkbox" checked={secili} disabled={mesgul}
                        onChange={() => yap(() => turGuncelle(tur.kod, {
                          celisen: secili ? (tur.celisen ?? []).filter((k) => k !== t.kod) : [...(tur.celisen ?? []), t.kod],
                        }), true)} />
                      {t.ad}
                    </label>
                  )
                })}
              </div>
            </div>
          )}

          {!tur.yerlesik && (
            <AnlamTanimi key={tur.kod} kod={tur.kod} tanim={tur.tanim ?? ''} ipucu={tur.ipucu ?? ''}
              esik={tur.anlam_esik ?? null} acik={anlamAcik} mesgul={mesgul} cagriAc={cagriAc}
              onKaydet={(t, i, e) => yap(() => turGuncelle(tur.kod, { tanim: t, ipucu: i, anlam_esik: e ?? 0 }), true)}
              onListeyeEkle={(m) => ekle('ara', m)} renk={renkOf(tur)} />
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

    </div>
  )
}

/** Ayarları dosyaya indir / dosyadan yükle: test sunucusunda hazırlanan türleri ve listeleri canlıya taşımak için. */
/** Uygula'nın dokunmadığı incelenmiş çağrılar: tek tek açılır ya da yeniden flag'lenir (incelemeler korunur). */
