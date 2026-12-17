# Razorpay — local test billing

SmartRoute subscriptions use Razorpay (Pro / Enterprise). Test mode is free and works from India. No live charges until you switch the dashboard to Live mode.

## Setup

1. Create an account at [dashboard.razorpay.com](https://dashboard.razorpay.com) and stay in **Test mode**.
2. Copy **Key Id** (`rzp_test_…`) and **Key Secret** from Settings → API keys.
3. Create two **Subscription plans** (monthly):
   - Pro — ₹49
   - Enterprise — ₹499
4. Copy each `plan_…` id.

Add to `.env` and restart the API:

```
RAZORPAY_KEY_ID=rzp_test_...
RAZORPAY_KEY_SECRET=...
RAZORPAY_PLAN_PRO=plan_...
RAZORPAY_PLAN_ENTERPRISE=plan_...
RAZORPAY_WEBHOOK_SECRET=...
```

## Webhook

In test mode, Razorpay → Account & Settings → Webhooks → Add:

- URL: `https://<public-host>/api/v1/billing/webhook`
- Events: `subscription.activated`, `subscription.charged`, `subscription.cancelled`, `subscription.completed`, `subscription.halted`, `payment.failed`
- Secret: the same value as `RAZORPAY_WEBHOOK_SECRET`

Localhost is not reachable from Razorpay. Use a tunnel (ngrok or Cloudflare Tunnel) and point the webhook at that URL.

## Try a payment

1. `make dev`
2. Sign in → **Settings → Billing & Plans** → **Upgrade**
3. Razorpay opens its hosted page (`short_url`)
4. Pay with a [test card](https://razorpay.com/docs/payments/payments/test-card-upi-details/) (`4111 1111 1111 1111`) or test UPI `success@razorpay`
5. The webhook sets the workspace plan and rate limits

Duplicate webhook deliveries are ignored via Redis (`razorpay:event:{id}`).

## Live mode

Use live keys (`rzp_live_…`), live plan ids, and a new webhook secret on `https://your-api/api/v1/billing/webhook`. Complete one small real subscription before announcing billing. Check env with `make verify-razorpay`.
