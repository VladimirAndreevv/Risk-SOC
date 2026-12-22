#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sudo k3s ctr images import "${1:-risk-images.tar}"
sudo k3s ctr images ls | grep risk-demo
