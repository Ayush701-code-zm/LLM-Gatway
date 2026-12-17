#!/usr/bin/env bash
# Verify Razorpay billing env vars are set (does not call the Razorpay API).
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

echo "Razorpay environment check"
echo "=========================="

check_var RAZORPAY_KEY_ID
check_var RAZORPAY_KEY_SECRET
check_var RAZORPAY_WEBHOOK_SECRET
check_var RAZORPAY_PLAN_PRO
check_var RAZORPAY_PLAN_ENTERPRISE
check_var API_BASE_URL

if [[ -n "${RAZORPAY_KEY_ID:-}" && "${RAZORPAY_KEY_ID}" == rzp_test_* ]]; then
  echo "⚠ RAZORPAY_KEY_ID is a test key (rzp_test_…)"
fi

if [[ -n "${RAZORPAY_KEY_ID:-}" && "${RAZORPAY_KEY_ID}" == rzp_live_* ]]; then
  echo "✓ RAZORPAY_KEY_ID is a live key"
fi

if [[ $MISSING -eq 1 ]]; then
  echo ""
  echo "Set missing variables before enabling billing. See docs/RAZORPAY.md"
  exit 1
fi

echo ""
echo "All required Razorpay variables are present."
