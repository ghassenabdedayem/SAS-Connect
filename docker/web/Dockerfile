# Image de l'application web (back-office) : build Vite, servie par Caddy (fichiers statiques
# + reverse-proxy /api, voir Caddyfile). Contexte de build = racine du dépôt (nécessaire pour
# copier `shared/api`, dépendance `file:` du package web).
#
#   docker build -f docker/web/Dockerfile -t sas-connect-web .

FROM node:22-slim AS build
WORKDIR /repo
COPY shared/api ./shared/api
COPY web ./web
WORKDIR /repo/web
RUN npm ci
RUN npm run build

FROM caddy:2-alpine
COPY docker/web/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /repo/web/dist /srv/web
