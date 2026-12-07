# Zweistufig: Node braucht es NUR zum Bauen. Zur Laufzeit läuft ausschließlich
# nginx mit den fertigen Dateien — entscheidend auf dem Pi (1 GB RAM).
FROM node:25-alpine AS build

WORKDIR /build

# Heap deckeln, sonst holt sich Node auf dem Pi zu viel und wird OOM-gekillt.
ENV NODE_OPTIONS=--max-old-space-size=512

# Erst die Manifeste: solange sich Abhängigkeiten nicht ändern, greift der
# Layer-Cache und npm läuft beim Deploy gar nicht erst.
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund --fetch-retries=5 --fetch-retry-maxtimeout=120000

COPY . .
RUN npm run build

# --- Laufzeit: nur nginx + dist ------------------------------------------------
FROM nginx:alpine

COPY --from=build /build/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Gemeinsame Proxy-Einstellungen für /api/ und den Alias-Host api.saddlequest.de
COPY nginx-api-proxy.inc /etc/nginx/sq-api-proxy.inc
COPY nginx-security-headers.inc /etc/nginx/sq-security-headers.inc

EXPOSE 80
