#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

read -rsp 'Cloudflare API token: ' api_token && echo

kubectl create secret generic cloudflare-api-token \
  --namespace cert-manager \
  --from-literal=api-token="$api_token" \
  --dry-run=client --output yaml \
  | kubeseal \
      --controller-namespace sealed-secrets \
      --controller-name sealed-secrets-controller \
      --format yaml \
  > cloudflare-api-token.yaml
