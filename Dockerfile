# ---------- 1) build do frontend (React + Vite)
FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- 2) backend (Flask + Gunicorn) servindo API e o build
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DATA_DIR=/data STATIC_DIR=/app/static PORT=8000 HOME=/tmp
WORKDIR /app
# Ghostscript: compactação dos PDFs (reduz currículos escaneados/com fotos)
# LibreOffice Writer (sem interface): converte currículos em Word (.docx/.doc/.odt/.rtf) para PDF
RUN apt-get update && apt-get install -y --no-install-recommends ghostscript \
      libreoffice-writer-nogui fonts-liberation fonts-dejavu-core fonts-crosextra-carlito fonts-crosextra-caladea \
    && rm -rf /var/lib/apt/lists/* /usr/share/doc/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /app/dist ./static
RUN useradd -r -u 10001 app && mkdir -p /data && chown -R app /data /app
USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/saude')" || exit 1
CMD ["sh", "-c", "gunicorn -w ${WEB_WORKERS:-2} --threads 4 -b 0.0.0.0:${PORT} --timeout 300 --forwarded-allow-ips='*' --access-logfile - wsgi:app"]
