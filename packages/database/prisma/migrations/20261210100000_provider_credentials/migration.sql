-- BYOK: workspace-owned LLM provider credentials
CREATE TABLE IF NOT EXISTS "provider_credentials" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "workspace_id" UUID NOT NULL,
    "provider" "ProviderName" NOT NULL,
    "encrypted_api_key" TEXT NOT NULL,
    "key_prefix" TEXT NOT NULL,
    "label" TEXT,
    "created_by_id" UUID,
    "last_validated_at" TIMESTAMP(3),
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "provider_credentials_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "provider_credentials_workspace_id_provider_key"
    ON "provider_credentials"("workspace_id", "provider");

CREATE INDEX IF NOT EXISTS "provider_credentials_workspace_id_idx"
    ON "provider_credentials"("workspace_id");

ALTER TABLE "provider_credentials"
    ADD CONSTRAINT "provider_credentials_workspace_id_fkey"
    FOREIGN KEY ("workspace_id") REFERENCES "workspaces"("id")
    ON DELETE CASCADE ON UPDATE CASCADE;
