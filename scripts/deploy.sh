#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
k(){ sudo k3s kubectl "$@"; }
server="${1:-user}"
k get node "$server" >/dev/null
k get node risk-worker >/dev/null
k wait --for=condition=Ready "node/$server" node/risk-worker --timeout=120s
if [[ "$server" == risk-worker ]]; then echo "Укажите отдельный узел control plane" >&2; exit 1; fi
k label node "$server" risk-role=data --overwrite
k create namespace risk --dry-run=client -o yaml | k apply -f -
if ! k -n risk get secret risk-secrets >/dev/null 2>&1; then
  pg=$(openssl rand -hex 20); ch=$(openssl rand -hex 20); gf=$(openssl rand -hex 16)
  k -n risk create secret generic risk-secrets --from-literal=pg-password="$pg" --from-literal=ch-password="$ch" --from-literal=grafana-password="$gf"
fi
cm(){ local name="$1"; shift; k -n risk create configmap "$name" "$@" --dry-run=client -o yaml | k apply -f -; }
cm postgres-init --from-file=init.sql=k8s/postgres.sql
cm clickhouse-init --from-file=init.sql=k8s/clickhouse.sql
cm prometheus-config --from-file=prometheus.yml=k8s/prometheus.yml --from-file=alerts.yml=k8s/alerts.yml
cm grafana-datasources --from-file=datasources.yml=grafana/datasources.yml
cm grafana-provider --from-file=provider.yml=grafana/provider.yml
cm grafana-dashboards --from-file=grafana/risk-business.json --from-file=grafana/risk-infra.json
k -n risk apply -f k8s/workloads.yaml
k -n risk get pods -o wide
printf '\nGrafana: http://IP_ПЕРВОГО_НОУТБУКА:30300, user=admin\n'
printf 'Пароль: sudo k3s kubectl -n risk get secret risk-secrets -o jsonpath=\x27{.data.grafana-password}\x27 | base64 -d; echo\n'
