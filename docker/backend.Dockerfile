# API ve işçi (worker) aynı imajı kullanır. Modeller imaja GİRMEZ: çalışırken /modeller'e bağlanır.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/*
# uygulama ayrıcalıksız kullanıcıyla çalışır (giris.sh kökten bu kullanıcıya geçer)
RUN groupadd --gid 10001 flag \
    && useradd --uid 10001 --gid 10001 --create-home --home-dir /home/flag flag \
    && mkdir -p /veri/sesler /veri/bilou && chown -R flag:flag /veri

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt "psycopg[binary]>=3.1"
# Anlamdan bul (K-031) isteğe bağlı: imaja torch (CPU) + gliner2 ekler (~1 GB). Açmak için .env'de ANLAM=1
ARG ANLAM=0
COPY backend/requirements-anlam.txt backend/requirements-anlam.txt
RUN if [ "$ANLAM" = "1" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir -r backend/requirements-anlam.txt; fi

# yalnız backend (flagapi + cekirdek): eğitim/ölçüm betikleri (src/) imaja girmez
COPY backend/flagapi/ backend/flagapi/
COPY backend/cekirdek/ backend/cekirdek/
COPY backend/kufur_listesi.txt backend/

COPY docker/giris.sh /usr/local/bin/giris.sh
RUN chmod 755 /usr/local/bin/giris.sh

ENV PYTHONUNBUFFERED=1 \
    HOME=/home/flag \
    MODELLER_KOK=/modeller \
    STT_MOTORU=whisper \
    WHISPER_CIHAZ=cpu \
    DEPO_DIR=/veri/sesler \
    VERI_DIR=/veri/bilou
WORKDIR /app/backend
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/api/saglik')" || exit 1
ENTRYPOINT ["/usr/local/bin/giris.sh"]
CMD ["uvicorn", "flagapi.api:app", "--host", "0.0.0.0", "--port", "8001", "--timeout-keep-alive", "120"]
