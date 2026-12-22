#!/usr/bin/env bash
# Необязательно: заранее скачать инфраструктурные образы Docker и сохранить для импорта в K3s.
set -euo pipefail
cd "$(dirname "$0")/.."
images=(postgres:16.6 apache/kafka:3.7.2 clickhouse/clickhouse-server:24.8 grafana/grafana:11.6.0 prom/prometheus:v3.2.1 registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.15.0)
for image in "${images[@]}"; do sudo docker pull "$image"; done
sudo docker save -o risk-infra-images.tar "${images[@]}"
sudo chown "$(id -u):$(id -g)" risk-infra-images.tar
sudo k3s ctr images import risk-infra-images.tar
