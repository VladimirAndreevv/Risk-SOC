#!/usr/bin/env bash
# Создание (или смена пароля) отдельной учётной записи для pgAdmin. Пароль вводится в psql.
set -euo pipefail
sudo k3s kubectl -n risk exec -i postgres-0 -- psql -v ON_ERROR_STOP=1 -U risk -d risk_db <<'SQL'
DO $$ BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'risk_viewer') THEN
  CREATE ROLE risk_viewer LOGIN;
 END IF;
END $$;
ALTER ROLE risk_viewer WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE risk_db TO risk_viewer;
GRANT USAGE ON SCHEMA public TO risk_viewer;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO risk_viewer;
ALTER DEFAULT PRIVILEGES FOR ROLE risk IN SCHEMA public GRANT SELECT ON TABLES TO risk_viewer;
SQL
sudo k3s kubectl -n risk exec -it postgres-0 -- psql -U risk -d risk_db -c '\password risk_viewer'
