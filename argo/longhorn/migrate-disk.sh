#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <node>" >&2
  exit 1
fi

node="$1"
namespace=longhorn-system
old_path=/var/lib/longhorn
new_path=/var/mnt/longhorn
new_disk=var-mnt-longhorn

longhorn_node() {
  kubectl --namespace "$namespace" get nodes.longhorn.io "$node" --output json
}

patch_disks() {
  kubectl --namespace "$namespace" patch nodes.longhorn.io "$node" --type merge \
    --patch "$(jq -n --argjson disks "$1" '{spec: {disks: $disks}}')"
}

disk_by_path() {
  longhorn_node | jq -r --arg path "$1" \
    '.spec.disks | to_entries[] | select(.value.path | rtrimstr("/") == $path) | .key'
}

replicas_on_old_path() {
  kubectl --namespace "$namespace" get replicas.longhorn.io --output json \
    | jq --arg node "$node" --arg path "$old_path" \
        '[.items[] | select(.spec.nodeID == $node and (.spec.diskPath | rtrimstr("/")) == $path)] | length'
}

disk_ready() {
  longhorn_node | jq -r --arg disk "$1" \
    '[.status.diskStatus[$disk].conditions // [] | .[] | select(.type == "Ready") | .status][0] // "Unknown"'
}

talosctl --nodes "$node" list "$new_path" > /dev/null

old_disk="$(disk_by_path "$old_path")"
reserved="${RESERVED:-}"

if [[ -n "$old_disk" ]]; then
  reserved="$(longhorn_node | jq -r --arg disk "$old_disk" '.spec.disks[$disk].storageReserved')"
  echo "$node: evicting replicas from $old_disk ($old_path), keeping storageReserved=$reserved"
  patch_disks "$(jq -n --arg disk "$old_disk" '{($disk): {allowScheduling: false, evictionRequested: true}}')"

  while left="$(replicas_on_old_path)" && [[ "$left" -gt 0 ]]; do
    echo "$node: $left replicas left on $old_path"
    sleep 30
  done

  echo "$node: removing $old_disk"
  patch_disks "$(jq -n --arg disk "$old_disk" '{($disk): null}')"
  while [[ -n "$(longhorn_node | jq -r --arg disk "$old_disk" '.status.diskStatus[$disk] // empty | "present"')" ]]; do
    sleep 5
  done
fi

if [[ -z "$(disk_by_path "$new_path")" ]]; then
  if [[ -z "$reserved" ]]; then
    echo "$node: $old_path is already gone; set RESERVED to the storageReserved bytes for $new_path" >&2
    exit 1
  fi

  echo "$node: adding $new_disk ($new_path)"
  patch_disks "$(jq -n --arg disk "$new_disk" --arg path "$new_path" --argjson reserved "$reserved" \
    '{($disk): {path: $path, diskType: "filesystem", allowScheduling: true, evictionRequested: false, storageReserved: $reserved, tags: []}}')"
fi

until [[ "$(disk_ready "$(disk_by_path "$new_path")")" == "True" ]]; do
  sleep 5
done

echo "$node: $new_path is ready"
