#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"
lock_check=$(mktemp)
trap 'rm -f "${lock_check}"' EXIT

uv pip compile \
  --generate-hashes \
  --no-binary lgpio \
  --python-platform aarch64-unknown-linux-gnu \
  --python-version 3.11 \
  --output-file "${lock_check}" \
  requirements.txt \
  requirements-uv.txt
sed -i \
  '2s|--output-file .* requirements.txt|--output-file requirements.lock.txt requirements.txt|' \
  "${lock_check}"
if ! cmp -s requirements.lock.txt "${lock_check}"; then
  diff -u requirements.lock.txt "${lock_check}" || true
  exit 1
fi
