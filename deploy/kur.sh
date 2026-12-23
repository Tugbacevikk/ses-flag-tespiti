#!/usr/bin/env sh
# Ses Flag Tespiti — internetsiz kurulum (Linux). Paket klasöründe çalıştırın:  sh kur.sh
# Ne yapar: dosyaları doğrular → imajları yükler → .env'i hazırlar (ilk kurulumda) → sistemi başlatır → kontrol.
# Güncellemede aynı komut: veritabanı yeni sürüme kendiliğinden geçer (önce yedek alınır).
set -eu
cd "$(dirname "$0")"

echo "1/5 dosyalar doğrulanıyor (SHA256SUMS)…"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c --quiet SHA256SUMS || { echo "HATA: dosyalar bozuk ya da eksik kopyalanmış"; exit 1; }
fi

echo "2/5 Docker imajları yükleniyor (birkaç dakika)…"
command -v docker >/dev/null 2>&1 || { echo "HATA: Docker kurulu değil (docs/yonetici_kilavuzu.md: Gereksinimler)"; exit 1; }
docker load -i imajlar.tar

if [ ! -f .env ]; then
  echo "3/5 .env oluşturuluyor…"
  cp .env.ornek .env
  SIFRE=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
  ANAHTAR=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
  sed -i "s/^POSTGRES_SIFRE=.*/POSTGRES_SIFRE=$SIFRE/" .env
  printf '\nAPI_ANAHTARI=%s\n' "$ANAHTAR" >> .env
  echo "   yönetici anahtarı .env içinde (API_ANAHTARI). Kişi başına anahtar için: docs/yonetici_kilavuzu.md (Kullanıcılar)"
else
  echo "3/5 .env zaten var: korunuyor (güncelleme)"
  if docker compose ps --status running postgres 2>/dev/null | grep -q postgres; then
    mkdir -p yedekler
    YEDEK="yedekler/guncelleme_oncesi_$(date +%Y%m%d_%H%M%S).dump"
    docker compose exec -T postgres pg_dump -Fc -U flag -d flag > "$YEDEK" && echo "   veritabanı yedeği: $YEDEK"
  fi
  if [ -f SURUM ]; then
    YENI=$(grep -m1 '^SURUM=' .env.ornek | cut -d= -f2)
    sed -i "s/^SURUM=.*/SURUM=$YENI/" .env
  fi
fi

echo "4/5 sistem başlatılıyor…"
docker compose up -d --no-build

echo "5/5 kontrol (API açılırken 1-2 dakika sürebilir)…"
i=0
until docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/api/saglik')" >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -gt 60 ] && { echo "API açılmadı: docker compose logs api"; exit 1; }; sleep 5
done
sleep 15  # işçiler ilk kalp atışını yazsın (yoksa kontrol "işçiler kayıtlı değil" uyarısı verir)
docker compose exec -T api python -m flagapi.kontrol || true
echo
PORT=$(grep -m1 '^WEB_PORT=' .env | cut -d= -f2 || true)
echo "Kurulum tamam. Arayüz: http://<sunucu>:${PORT:-8080}"
