import type { CSSProperties } from 'react'
import { bilgi, sureYaz, turAranir } from '../../lib/flagler'
import { FLAG_TURLERI, type AnalizSonucu, type Flag, type FlagTuru } from '../../types'
import { FlagNeden } from './FlagNeden'

/** Çağrı ekranının sağındaki flag listesi: flag'e git, gerekçe, Doğru / Yanlış / Tür… kararları.
 *  Durum ve klavye kısayolları Sonuc'ta; bu bileşen yalnız gösterir ve olayları yukarı iletir. */
export function FlagListesi({ sonuc, flagler, gorunen, duzenlenebilir, calisiyor, seciliFlag, durumu, onUzerinde, onGit, onIslem }: {
  sonuc: AnalizSonucu
  flagler: Flag[]
  gorunen: Flag[]
  duzenlenebilir: boolean
  calisiyor: boolean
  seciliFlag: Flag | null
  durumu: (f: Flag) => string | null
  onUzerinde: (f: Flag | null) => void
  onGit: (f: Flag) => void
  onIslem: (f: Flag, islem: 'flag_dogru' | 'flag_sil' | 'flag_tur', tur?: FlagTuru) => void
}) {
  return (
    <aside className="flag-liste" aria-label="Flag listesi">
      <div className="flag-liste-ust">
        <h3>Flag'ler <span className="soluk">{gorunen.length}</span></h3>
        {gorunen.length > 0 && (
          <span className="kisayollar" title="Klavye: J sonraki, K önceki flag; D doğru, X yanlış; boşluk oynat / durdur">
            <span><kbd>J</kbd><kbd>K</kbd> gez</span>
            {duzenlenebilir && <span><kbd>D</kbd><kbd>X</kbd> karar</span>}
          </span>
        )}
      </div>
      {gorunen.length === 0 && <p className="soluk kucuk">{flagler.length ? 'Seçili türlerde flag yok.' : 'Bu çağrıda flag bulunmadı.'}</p>}
      <ol>
        {gorunen.map((f, i) => {
          const d = duzenlenebilir ? durumu(f) : null
          return (
            <li key={i}>
              <div
                className={`flag-satir ${seciliFlag === f ? 'secili' : ''}`}
                style={{ '--renk': bilgi(f.tur).renk } as CSSProperties}
                onMouseEnter={() => onUzerinde(f)} onMouseLeave={() => onUzerinde(null)}
                ref={(el) => { if (seciliFlag === f) el?.scrollIntoView({ block: 'nearest' }) }}
              >
                <button className="flag-ana" onClick={() => onGit(f)}>
                  <span className="flag-ust">
                    <span className="rozet">
                      {bilgi(f.tur).ad}
                      {sonuc.siralar[f.siraIndex].konusmaci === 'TEMSILCI' && <span className="kim"> · temsilci</span>}
                    </span>
                    <span className="zaman">{sureYaz(f.bas)}</span>
                  </span>
                  <span className="flag-metin">“{f.metin}”</span>
                  <FlagNeden kelimeler={sonuc.siralar[f.siraIndex].kelimeler.slice(f.kelimeBas, f.kelimeBit + 1)} />
                </button>
                {duzenlenebilir && (
                  <div className="flag-eylemler">
                    {d ? (
                      <span className="durum-rozet">{d === 'onayli' ? '✓ onaylandı' : 'elle düzeltildi'}</span>
                    ) : (
                      <button className="mini dogru" disabled={calisiyor} onClick={() => onIslem(f, 'flag_dogru')}
                        title="Bu flag doğru (seçiliyken D)">✓ Doğru</button>
                    )}
                    <button className="mini yanlis" disabled={calisiyor} onClick={() => onIslem(f, 'flag_sil')}
                      title="Bu flag yanlış: kaldır (seçiliyken X)">✗ Yanlış</button>
                    <select className="mini" value="" disabled={calisiyor} aria-label="Türü değiştir"
                      onChange={(e) => e.target.value && onIslem(f, 'flag_tur', e.target.value as FlagTuru)}>
                      <option value="">Tür…</option>
                      {FLAG_TURLERI.filter((t) => t !== f.tur && turAranir(t, sonuc.siralar[f.siraIndex].konusmaci)).map((t) => (
                        <option key={t} value={t}>{bilgi(t).ad}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            </li>
          )
        })}
      </ol>
    </aside>
  )
}
