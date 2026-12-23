/** Backend API'si, alana göre bölünmüş (23.12.2026). Sayfalar `from '../api'` ile alır; dosyalar:
 *  istemci (adres, anahtar, istek, görev izleme) · cagrilar · listeler · sistem · veri */
// istemci'nin iç yardımcıları (istek, gorevIstegi, JSON_BASLIK) bilerek dışa verilmez
export { API_URL, BackendYokHatasi, type GorevDurumu } from './istemci'
export * from './cagrilar'
export * from './listeler'
export * from './sistem'
export * from './veri'
