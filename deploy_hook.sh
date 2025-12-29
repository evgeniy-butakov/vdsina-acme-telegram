#!/usr/bin/env bash
set -euo pipefail
LINEAGE="${RENEWED_LINEAGE:-}"
[[ -z "${LINEAGE}" ]] && exit 0
DOMAIN="$(basename "${LINEAGE}")"
python /app/notify.py "✅ Certificate renewed (${DOMAIN})\nFiles: ${LINEAGE}/fullchain.pem, ${LINEAGE}/privkey.pem" || true
