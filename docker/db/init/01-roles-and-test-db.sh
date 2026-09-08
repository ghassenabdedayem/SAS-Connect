#!/bin/bash
# Exécuté une seule fois par l'image postgres, à la création du volume.
# Crée le rôle applicatif (SPECS §4.5) et la base de test. Idempotent côté rôle.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    DO \$\$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sasconnect_app') THEN
            CREATE ROLE sasconnect_app LOGIN PASSWORD '${APP_DB_PASSWORD}';
        END IF;
    END
    \$\$;
    CREATE DATABASE sasconnect_test OWNER "$POSTGRES_USER";
EOSQL
