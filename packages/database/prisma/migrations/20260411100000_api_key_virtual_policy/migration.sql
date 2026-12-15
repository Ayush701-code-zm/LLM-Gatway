-- Virtual key policy fields on api_keys
ALTER TABLE "api_keys"
    ADD COLUMN IF NOT EXISTS "allowed_models" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    ADD COLUMN IF NOT EXISTS "allowed_providers" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    ADD COLUMN IF NOT EXISTS "budget_limit_usd" DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS "key_metadata" JSONB;
