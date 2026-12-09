#!/usr/bin/env bash
# Verify SMTP env vars are set (does not send email).
# Mailhog (SMTP_PORT=1025) only requires SMTP_HOST + EMAIL_FROM.
set -euo pipefail

MISSING=0

check_var() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "✗ $name is not set"
    MISSING=1
  else
    echo "✓ $name is set"
  fi
}

echo "Email (SMTP) environment check"
echo "=============================="

check_var SMTP_HOST
check_var EMAIL_FROM

SMTP_PORT="${SMTP_PORT:-587}"
echo "✓ SMTP_PORT is ${SMTP_PORT}"

if [[ "$SMTP_PORT" == "1025" ]]; then
  echo "✓ Mailhog mode — SMTP_USER/SMTP_PASS not required"
else
  check_var SMTP_USER
  check_var SMTP_PASS
fi

if [[ -n "${EMAIL_FROM:-}" && "$EMAIL_FROM" != *"@"* ]]; then
  echo "⚠ EMAIL_FROM does not look like an email address"
fi

if [[ $MISSING -eq 1 ]]; then
  echo ""
  echo "Set missing variables before enabling transactional email."
  echo "Local: make infra  (Mailhog) + SMTP_HOST=localhost SMTP_PORT=1025 EMAIL_FROM=..."
  echo "Without SMTP, password reset and team invites are skipped."
  exit 1
fi

echo ""
echo "All required SMTP variables are present."
