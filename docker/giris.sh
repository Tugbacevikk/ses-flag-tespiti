#!/bin/sh
# Backend imajının giriş noktası: kök olarak başlar, yalnız yazılacak klasörlerin sahipliğini düzeltir ve uygulamayı
# ayrıcalıksız "flag" kullanıcısıyla (uid/gid 10001) çalıştırır. Eski kurulumdan kalan, kök sahipli hacimler
# (sesler) ve Linux'ta bağlanan klasörler (data/bilou, gelen) böylece elle chown gerektirmez.
# Compose'ta "user:" ile zaten kök olmayan biri verilirse doğrudan çalışır.
set -e
if [ "$(id -u)" = "0" ]; then
  for k in /veri/sesler /veri/bilou /gelen; do
    if [ -d "$k" ] && [ "$(stat -c %u "$k")" != "10001" ]; then
      chown -R 10001:10001 "$k" 2>/dev/null || echo "uyarı: $k sahipliği değiştirilemedi (salt okunur ya da Windows bağlaması olabilir)" >&2
    fi
  done
  exec setpriv --reuid=10001 --regid=10001 --init-groups "$@"
fi
exec "$@"
