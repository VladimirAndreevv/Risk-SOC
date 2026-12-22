#!/usr/bin/env bash
set -euo pipefail
k(){ sudo k3s kubectl "$@"; }
k get nodes -o wide
k -n risk get pods -o wide
k -n risk get pvc
k -n risk exec postgres-0 -- psql -U risk -d risk_db -c 'SELECT (SELECT count(*) FROM transactions) AS transactions,(SELECT count(*) FROM decisions) AS decisions,(SELECT count(*) FROM incidents) AS incidents,(SELECT count(*) FROM incidents WHERE NOT exported) AS etl_pending;'
k -n risk exec clickhouse-0 -- sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --query "SELECT count() FROM risk_dwh.incident_facts FINAL"'
