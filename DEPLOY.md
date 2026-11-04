# Déploiement — VM GCP unique + CI/CD GitHub Actions

Hors périmètre v1 de `SPECS.md` §1.3 (« Déploiement cloud (GCP, Cloud Run, Cloud SQL) »).
Décision explicite du propriétaire du projet (2026-09-13), notée dans `_ai/PROGRESS.md`.
Architecture volontairement simple : **une VM**, PostgreSQL en conteneur dessus (pas de
Cloud SQL managé), Docker Compose, images construites et déployées par GitHub Actions.

## Limite à connaître avant de commencer

Le backend **refuse de démarrer** en `APP_ENV=production` avec `SMS_PROVIDER=log`
(garde-fou `backend/app/core/config.py::check_startup_guards`, SPECS §10.4) — et `log` est la
seule valeur implémentée (`Literal["log"]`), aucune passerelle SMS n'ayant été retenue (hors
périmètre, `CLAUDE.md` interdit d'en inventer une). On déploie donc en **`APP_ENV=staging`**
(même niveau d'exigence que `production` — pas de bascule OTP dev, clés obligatoires — sauf
cette contrainte-là). Conséquence concrète : **le back-office (agents/admin, mot de passe)
fonctionne pleinement ; l'app cliente (OTP par téléphone) ne peut pas être utilisée par de
vrais clients** tant qu'aucune passerelle SMS réelle n'est branchée — le code OTP ne part que
dans les journaux du conteneur `api`, inaccessibles depuis l'extérieur. Le jour où une
passerelle est choisie et implémentée, passer `SMS_PROVIDER` puis `APP_ENV=production`.

## Architecture

```
Internet ──> Caddy (conteneur "web", ports 80/443)
                 ├── fichiers statiques du back-office (build Vite)
                 └── reverse-proxy /api/* ──> conteneur "api" (FastAPI)
                                                     └── conteneur "db" (PostgreSQL, réseau interne, aucun port publié)
```

Une seule origine publique : le cookie de rafraîchissement staff (`HttpOnly`,
`SameSite=strict`) circule sans configuration CORS, comme en local avec le proxy Vite.

## 1. Créer la VM (une fois)

Depuis votre machine, avec `gcloud` authentifié sur le projet, ou depuis Cloud Shell dans la
console GCP (rien à installer) :

```bash
PROJECT_ID=<votre-id-de-projet>
gcloud config set project "$PROJECT_ID"
gcloud services enable compute.googleapis.com

# IP statique (sinon elle change à chaque redémarrage de la VM)
gcloud compute addresses create sasconnect-ip --region=europe-west9

# Pare-feu : SSH, HTTP, HTTPS
gcloud compute firewall-rules create sasconnect-allow-web \
  --allow=tcp:22,tcp:80,tcp:443 --direction=INGRESS

# VM (Debian 12, 2 vCPU / 4 Go — suffisant pour PostgreSQL + API + web sur un seul dossier de démo)
gcloud compute instances create sasconnect-vm \
  --zone=europe-west9-a \
  --machine-type=e2-medium \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-size=20GB --boot-disk-type=pd-balanced \
  --address=$(gcloud compute addresses describe sasconnect-ip --region=europe-west9 --format='value(address)')
```

Notez l'adresse IP affichée (ou `gcloud compute addresses describe sasconnect-ip --region=europe-west9 --format='value(address)'`).

## 2. Préparer la VM (une fois)

```bash
gcloud compute ssh sasconnect-vm --zone=europe-west9-a
```

Sur la VM :

```bash
# Docker Engine + plugin compose (dépôt officiel Docker, pas la version Debian obsolète)
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
newgrp docker   # ou se déconnecter/reconnecter

sudo mkdir -p /opt/sas-connect
sudo chown "$USER":"$USER" /opt/sas-connect
```

Créer une clé SSH dédiée au déploiement (sur votre machine, pas sur la VM) :

```bash
ssh-keygen -t ed25519 -f ./sasconnect_deploy_key -N ""
gcloud compute ssh sasconnect-vm --zone=europe-west9-a -- \
  "echo '$(cat ./sasconnect_deploy_key.pub)' >> ~/.ssh/authorized_keys"
```

Gardez `sasconnect_deploy_key` (la clé privée) : c'est le secret `GCP_VM_SSH_KEY` de l'étape 5.

## 3. Copier les fichiers de déploiement sur la VM (une fois)

Depuis votre machine, à la racine du dépôt :

```bash
scp docker-compose.prod.yml sasconnect-vm.<zone>:/opt/sas-connect/          # via IP externe, pas gcloud ssh (scp direct)
scp -r docker/db/init sasconnect-vm.<zone>:/opt/sas-connect/docker/db/init  # idem
```

Plus simple avec `gcloud compute scp` (gère l'auth pour vous) :

```bash
gcloud compute scp docker-compose.prod.yml sasconnect-vm:/opt/sas-connect/ --zone=europe-west9-a
gcloud compute scp --recurse docker/db/init sasconnect-vm:/opt/sas-connect/docker/db/init --zone=europe-west9-a
```

Puis créer `/opt/sas-connect/.env` **sur la VM** (jamais dans le dépôt) à partir de
`.env.prod.example` : le copier par `gcloud compute scp`, puis l'éditer directement sur la VM
(`nano /opt/sas-connect/.env`) pour renseigner les vraies valeurs. Générer les clés depuis
votre poste :

```bash
cd backend && uv run python -m app.cli.gen_keys
```

Renseigner aussi `IMAGE_API` / `IMAGE_WEB` avec `ghcr.io/<owner>/<repo>/api` et
`.../web` (minuscules) — `<owner>/<repo>` = votre dépôt GitHub.

## 4. Authentifier la VM auprès de GHCR (une fois)

Le paquet d'images est privé (même visibilité que le dépôt). Créer un
[jeton d'accès personnel (classic)](https://github.com/settings/tokens) avec le seul droit
`read:packages`, puis sur la VM :

```bash
echo '<le-jeton>' | docker login ghcr.io -u <votre-identifiant-github> --password-stdin
```

Cette authentification est persistée dans `~/.docker/config.json` : le pipeline CI/CD n'a
ensuite besoin d'aucun secret supplémentaire pour que `docker compose pull` fonctionne sur la
VM.

## 5. Secrets du dépôt GitHub

Settings → Secrets and variables → Actions, sur le dépôt :

| Secret | Valeur |
|---|---|
| `GCP_VM_HOST` | l'IP statique de la VM |
| `GCP_VM_USER` | votre nom d'utilisateur sur la VM (celui utilisé à l'étape 2) |
| `GCP_VM_SSH_KEY` | contenu de `sasconnect_deploy_key` (clé **privée**, en entier) |

`GITHUB_TOKEN` (poussée des images sur GHCR) est fourni automatiquement par GitHub Actions,
rien à créer.

## 6. Premier déploiement manuel (avant le premier push)

Pour ne pas dépendre du pipeline pour la toute première mise en route :

```bash
gcloud compute ssh sasconnect-vm --zone=europe-west9-a
cd /opt/sas-connect
docker compose -f docker-compose.prod.yml pull      # échoue tant qu'aucune image n'a été poussée : voir étape 7 d'abord
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head
docker compose -f docker-compose.prod.yml up -d
curl -s http://localhost/api/v1/health
```

## 7. Pousser sur GitHub → CI/CD

```bash
git remote add origin <url-de-votre-depot>
git push -u origin main
```

Le workflow `.github/workflows/ci-cd.yml` s'exécute : lint + tests backend (PostgreSQL réel en
service GitHub Actions), typecheck/lint/tests/build web, typecheck mobile, puis (uniquement sur
`main`) construction et publication des images `ghcr.io/<owner>/<repo>/api` et `.../web`, puis
déploiement par SSH (`pull`, migration, `up -d`). Chaque push sur `main` qui passe les tests est
donc automatiquement mis en production (au sens `staging`, cf. plus haut).

Créer ensuite les comptes de démonstration/réels :

```bash
gcloud compute ssh sasconnect-vm --zone=europe-west9-a -- \
  "cd /opt/sas-connect && docker compose -f docker-compose.prod.yml exec -T api python -m app.cli.create_superadmin --username admin --full-name 'Gérant'"
```

## 8. Brancher un domaine et HTTPS (dès qu'un domaine est disponible)

1. Pointer un enregistrement DNS `A` vers l'IP statique de la VM.
2. Sur la VM, dans `/opt/sas-connect/.env` : `SITE_ADDRESS=app.mon-domaine.tn` et
   `COOKIE_SECURE=true`.
3. `docker compose -f docker-compose.prod.yml up -d` (Caddy obtient le certificat Let's Encrypt
   automatiquement au redémarrage, tant que les ports 80/443 sont accessibles depuis Internet
   pour la validation ACME).

## Sauvegardes

Aucune sauvegarde automatisée n'est configurée par ce runbook (hors périmètre initial). Le
minimum avant tout usage réel :

```bash
gcloud compute ssh sasconnect-vm --zone=europe-west9-a -- \
  "docker exec sasconnect-db pg_dump -U sasconnect_owner sasconnect | gzip" > sasconnect-$(date +%F).sql.gz
```

À planifier (cron sur la VM ou export vers Cloud Storage) avant d'y mettre des données réelles
de clients.
