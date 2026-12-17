-- Replace Stripe customer id with Razorpay customer + subscription ids
ALTER TABLE "workspaces" RENAME COLUMN "stripe_customer_id" TO "razorpay_customer_id";
ALTER INDEX "workspaces_stripe_customer_id_key" RENAME TO "workspaces_razorpay_customer_id_key";

ALTER TABLE "workspaces"
    ADD COLUMN IF NOT EXISTS "razorpay_subscription_id" TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS "workspaces_razorpay_subscription_id_key"
    ON "workspaces"("razorpay_subscription_id");
