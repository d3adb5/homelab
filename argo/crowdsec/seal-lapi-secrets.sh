#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

kubectl create secret generic crowdsec-lapi-secrets \
  --namespace crowdsec \
  --from-literal=csLapiSecret="$(openssl rand -base64 48 | tr -d '\n')" \
  --from-literal=registrationToken="$(openssl rand -hex 24)" \
  --dry-run=client --output yaml \
  | kubeseal \
      --controller-namespace sealed-secrets \
      --controller-name sealed-secrets-controller \
      --format yaml \
  > lapi-secrets.yaml
