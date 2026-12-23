# Ses Flag Tespiti — internetsiz kurulum (Windows, Docker Desktop). Paket klasöründe:  powershell -ExecutionPolicy Bypass -File kur.ps1
# Ne yapar: dosyaları doğrular → imajları yükler → .env'i hazırlar (ilk kurulumda) → sistemi başlatır → kontrol.
# Güncellemede aynı komut: veritabanı yeni sürüme kendiliğinden geçer (önce yedek alınır).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "1/5 dosyalar doğrulanıyor (SHA256SUMS)..."
foreach ($satir in Get-Content SHA256SUMS) {
    $ozet, $dosya = $satir -split "  ", 2
    if ((Get-FileHash $dosya -Algorithm SHA256).Hash.ToLower() -ne $ozet) { throw "HATA: $dosya bozuk ya da eksik kopyalanmış" }
}

Write-Host "2/5 Docker imajları yükleniyor (birkaç dakika)..."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "HATA: Docker kurulu değil (docs/yonetici_kilavuzu.md: Gereksinimler)" }
docker load -i imajlar.tar
if ($LASTEXITCODE -ne 0) { throw "docker load başarısız" }

function RastgeleHex { -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) }) }
if (-not (Test-Path .env)) {
    Write-Host "3/5 .env oluşturuluyor..."
    $metin = Get-Content .env.ornek -Raw
    $metin = $metin -replace "(?m)^POSTGRES_SIFRE=.*", "POSTGRES_SIFRE=$(RastgeleHex)"
    $metin += "`nAPI_ANAHTARI=$(RastgeleHex)`n"
    Set-Content .env $metin -Encoding UTF8
    Write-Host "   yönetici anahtarı .env içinde (API_ANAHTARI). Kişi başına anahtar için: docs/yonetici_kilavuzu.md (Kullanıcılar)"
} else {
    Write-Host "3/5 .env zaten var: korunuyor (güncelleme)"
    if (docker compose ps --status running postgres 2>$null | Select-String postgres) {
        New-Item -ItemType Directory -Force yedekler | Out-Null
        $yedek = "yedekler/guncelleme_oncesi_$(Get-Date -Format yyyyMMdd_HHmmss).dump"
        docker compose exec -T postgres pg_dump -Fc -U flag -d flag -f /tmp/yedek.dump
        $kap = (docker compose ps -q postgres)
        docker cp "${kap}:/tmp/yedek.dump" $yedek
        Write-Host "   veritabanı yedeği: $yedek"
    }
    $yeni = (Select-String -Path .env.ornek -Pattern '^SURUM=(.*)$').Matches[0].Groups[1].Value
    (Get-Content .env) -replace '^SURUM=.*', "SURUM=$yeni" | Set-Content .env -Encoding UTF8
}

Write-Host "4/5 sistem başlatılıyor..."
docker compose up -d --no-build
if ($LASTEXITCODE -ne 0) { throw "docker compose up başarısız: docker compose logs" }

Write-Host "5/5 kontrol (API açılırken 1-2 dakika sürebilir)..."
$i = 0
do {
    Start-Sleep 5; $i++
    docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/api/saglik')" 2>$null | Out-Null
} until ($LASTEXITCODE -eq 0 -or $i -gt 60)
if ($LASTEXITCODE -ne 0) { throw "API açılmadı: docker compose logs api" }
Start-Sleep 15   # işçiler ilk kalp atışını yazsın (yoksa kontrol "işçiler kayıtlı değil" uyarısı verir)
docker compose exec -T api python -m flagapi.kontrol
Write-Host "`nKurulum tamam. Arayüz: http://<sunucu>:8080 (WEB_PORT ile değişir)"
