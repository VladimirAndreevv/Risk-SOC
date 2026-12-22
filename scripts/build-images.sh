#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Один актуальный исходный код для всех Python-ролей; два тега для соответствия стенду.
sudo docker build -t risk-demo/app:2.2 app
sudo docker tag risk-demo/app:2.2 risk-demo/app:2.0
sudo docker build -t risk-demo/spark:2.0 spark
sudo docker save -o risk-images.tar risk-demo/app:2.0 risk-demo/app:2.2 risk-demo/spark:2.0
sudo chown "$(id -u):$(id -g)" risk-images.tar
printf '\nОбразы: %s/risk-images.tar\n' "$PWD"
