"""Fill the local dashboard with 30 days of demo activity.

Idempotent: rows are marked and replaced on the next run.
Does not call paid provider APIs.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from smartroute.db import AsyncSessionLocal
from smartroute.lib.invites import store_invite

MAIN_SLUG = "smartroute-dev"
MARKER = "[demo]"
MAIN_REQUESTS = 4000
OTHER_REQUESTS = 180

PROMPTS = [
    "Summarize this support thread into three action items.",
    "Write a SQL query for monthly revenue by plan.",
    "Explain this stack trace and suggest a fix.",
    "Draft a release note for the routing change.",
    "Translate the product description into Hindi.",
    "Classify this ticket as billing, auth, or latency.",
    "Turn these bullet points into a short email.",
    "Extract the action items from the meeting notes.",
    "Rewrite this prompt so it is shorter and clearer.",
    "Compare gpt-4o-mini and gemini flash for this task.",
    "Generate pytest cases for the webhook signer.",
    "What is the cheapest model that can answer this?",
]

USERS = [
    ("priya@demo.smartroute.dev", "Priya Shah", "ADMIN"),
    ("rahul@demo.smartroute.dev", "Rahul Menon", "MEMBER"),
    ("meera@demo.smartroute.dev", "Meera Iyer", "MEMBER"),
    ("kabir@demo.smartroute.dev", "Kabir Das", "VIEWER"),
    ("nina@demo.smartroute.dev", "Nina Kapoor", "ADMIN"),
    ("owen@demo.smartroute.dev", "Owen Brooks", "MEMBER"),
]

WORKSPACES = [
    ("northwind-analytics", "Northwind Analytics", "PRO", True, "Product analytics workspace"),
    ("helix-support", "Helix Support", "FREE", True, "Customer support automations"),
    ("orbit-labs", "Orbit Labs", "ENTERPRISE", True, "Research workspace with SSO"),
    ("paused-sandbox", "Paused Sandbox", "FREE", False, "Inactive trial workspace"),
]

KEYS = [
    ("Demo · Production", "ACTIVE", ["chat:write", "analytics:read"], None, None),
    ("Demo · Playground", "ACTIVE", ["chat:write"], 30, None),
    ("Demo · Staging", "ACTIVE", ["chat:write", "analytics:read"], None, ["gpt-4o-mini", "gemini-2.0-flash"]),
    ("Demo · Billing bot", "REVOKED", ["chat:write"], None, None),
    ("Demo · CI", "EXPIRED", ["chat:write"], None, None),
]


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _uuid_array(ids: list[str]) -> str:
    return "ARRAY[" + ", ".join(f"{_q(item)}::uuid" for item in ids) + "]"


def _sql(sql: str):
    # SQLAlchemy text() treats ":" as a bind marker, so casts must be escaped.
    return text(sql.replace("::", "\\:\\:"))


async def _one(session, sql: str, **params):
    result = await session.execute(_sql(sql), params)
    return result.scalar_one()


async def _exec(session, sql: str, **params) -> None:
    await session.execute(_sql(sql), params)


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        admin_id = await _one(session, "SELECT id::text FROM users WHERE email = 'admin@smartroute.dev'")
        password_hash = await _one(
            session, "SELECT hashed_password FROM users WHERE email = 'admin@smartroute.dev'"
        )
        workspace_id = await _one(
            session, "SELECT id::text FROM workspaces WHERE slug = :slug", slug=MAIN_SLUG
        )
        if not admin_id or not workspace_id:
            raise SystemExit("Seed user or smartroute-dev workspace is missing. Run make seed first.")

        for email, name, _role in USERS:
            await _exec(
                session,
                """
                INSERT INTO users (id, email, hashed_password, name, email_verified, role, last_login_at, created_at, updated_at)
                VALUES (gen_random_uuid(), :email, :password_hash, :name, true, 'USER', NOW() - INTERVAL '2 hours', NOW() - INTERVAL '40 days', NOW())
                ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name, last_login_at = NOW() - INTERVAL '2 hours'
                """,
                email=email,
                password_hash=password_hash,
                name=name,
            )

        user_ids = {
            email: await _one(session, "SELECT id::text FROM users WHERE email = :email", email=email)
            for email, _name, _role in USERS
        }

        for slug, name, plan, active, description in WORKSPACES:
            await _exec(
                session,
                """
                INSERT INTO workspaces (
                    id, slug, name, description, plan, is_active, semantic_cache_enabled,
                    default_routing_strategy, created_at, updated_at
                ) VALUES (
                    gen_random_uuid(), :slug, :name, :description, CAST(:plan AS "PlanTier"), :active, true,
                    'COST_OPTIMIZED', NOW() - INTERVAL '20 days', NOW()
                )
                ON CONFLICT (slug) DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    plan = EXCLUDED.plan,
                    is_active = EXCLUDED.is_active
                """,
                slug=slug,
                name=name,
                description=description,
                plan=plan,
                active=active,
            )

        workspace_ids = {"smartroute-dev": workspace_id}
        for slug, *_rest in WORKSPACES:
            workspace_ids[slug] = await _one(
                session, "SELECT id::text FROM workspaces WHERE slug = :slug", slug=slug
            )

        memberships = [(workspace_id, admin_id, "OWNER")]
        for email, _name, role in USERS:
            memberships.append((workspace_id, user_ids[email], role))
        memberships.append((workspace_ids["northwind-analytics"], admin_id, "OWNER"))
        memberships.append((workspace_ids["northwind-analytics"], user_ids["priya@demo.smartroute.dev"], "ADMIN"))
        memberships.append((workspace_ids["helix-support"], admin_id, "OWNER"))
        memberships.append((workspace_ids["helix-support"], user_ids["rahul@demo.smartroute.dev"], "MEMBER"))
        memberships.append((workspace_ids["orbit-labs"], admin_id, "OWNER"))
        memberships.append((workspace_ids["orbit-labs"], user_ids["nina@demo.smartroute.dev"], "ADMIN"))
        memberships.append((workspace_ids["orbit-labs"], user_ids["owen@demo.smartroute.dev"], "MEMBER"))
        memberships.append((workspace_ids["paused-sandbox"], admin_id, "OWNER"))

        acme = await session.execute(text("SELECT id::text FROM workspaces WHERE slug = 'acme-enterprise'"))
        acme_id = acme.scalar_one_or_none()
        if acme_id:
            workspace_ids["acme-enterprise"] = acme_id
            memberships.append((acme_id, user_ids["nina@demo.smartroute.dev"], "ADMIN"))

        for ws_id, user_id, role in memberships:
            await _exec(
                session,
                """
                INSERT INTO workspace_members (id, workspace_id, user_id, role, joined_at, created_at, updated_at)
                VALUES (gen_random_uuid(), CAST(:ws AS uuid), CAST(:user_id AS uuid), CAST(:role AS "WorkspaceMemberRole"), NOW() - INTERVAL '18 days', NOW(), NOW())
                ON CONFLICT (workspace_id, user_id) DO NOTHING
                """,
                ws=ws_id,
                user_id=user_id,
                role=role,
            )

        limits = {
            "FREE": (10, 200, 500, 20000, 500000),
            "PRO": (60, 1000, 10000, 500000, 10000000),
            "ENTERPRISE": (1000, 20000, 100000, 2000000, 50000000),
        }
        for slug, _name, plan, _active, _description in WORKSPACES:
            rpm, rph, rpd, tpm, tpd = limits[plan]
            await _exec(
                session,
                """
                INSERT INTO rate_limits (
                    id, workspace_id, plan, requests_per_minute, requests_per_hour, requests_per_day,
                    tokens_per_minute, tokens_per_day, is_active, created_at, updated_at
                ) VALUES (
                    gen_random_uuid(), CAST(:ws AS uuid), CAST(:plan AS "PlanTier"),
                    :rpm, :rph, :rpd, :tpm, :tpd, true, NOW(), NOW()
                )
                ON CONFLICT (workspace_id) DO UPDATE SET plan = EXCLUDED.plan
                """,
                ws=workspace_ids[slug],
                plan=plan,
                rpm=rpm,
                rph=rph,
                rpd=rpd,
                tpm=tpm,
                tpd=tpd,
            )

        for statement in (
            "DELETE FROM fallback_events WHERE request_id IN (SELECT id FROM requests WHERE system_prompt = :marker)",
            "DELETE FROM routing_decisions WHERE request_id IN (SELECT id FROM requests WHERE system_prompt = :marker)",
            "DELETE FROM provider_logs WHERE request_id IN (SELECT id FROM requests WHERE system_prompt = :marker)",
            "DELETE FROM requests WHERE system_prompt = :marker",
            "DELETE FROM cache_entries WHERE prompt_hash LIKE 'demo-%'",
            "DELETE FROM notifications WHERE metadata->>'source' = 'demo'",
            "DELETE FROM audit_logs WHERE metadata->>'source' = 'demo'",
            "DELETE FROM webhook_deliveries WHERE payload->>'source' = 'demo'",
            "DELETE FROM webhooks WHERE name LIKE 'Demo %'",
            "DELETE FROM circuit_breaker_events WHERE reason LIKE 'demo:%'",
            "DELETE FROM health_checks WHERE details->>'source' = 'demo'",
            "DELETE FROM usage_metrics WHERE labels->>'source' = 'demo'",
            "DELETE FROM budget_alerts WHERE message LIKE 'Demo %'",
            "DELETE FROM budgets WHERE name LIKE 'Demo %'",
        ):
            await _exec(session, statement, marker=MARKER)

        key_ids: dict[str, list[str]] = {}
        for slug, ws_id in workspace_ids.items():
            names = KEYS if slug == MAIN_SLUG else KEYS[:2]
            ids: list[str] = []
            for name, status, scopes, rpm, models in names:
                key_name = name if slug == MAIN_SLUG else f"{name} · {slug}"
                scope_sql = "ARRAY[" + ", ".join(_q(item) for item in scopes) + "]::text[]"
                model_sql = "ARRAY[" + ", ".join(_q(item) for item in (models or [])) + "]::text[]"
                key_id = await _one(
                    session,
                    f"""
                    INSERT INTO api_keys (
                        id, workspace_id, created_by_id, name, key_hash, key_prefix, status,
                        expires_at, last_used_at, last_used_ip, request_count, scopes,
                        rate_limit_rpm, allowed_models, allowed_providers, created_at, updated_at,
                        revoked_at
                    ) VALUES (
                        gen_random_uuid(), CAST(:ws AS uuid), CAST(:admin AS uuid), :name,
                        :key_hash, :prefix, CAST(:status AS "ApiKeyStatus"),
                        CASE WHEN :status = 'EXPIRED' THEN NOW() - INTERVAL '1 day' ELSE NULL END,
                        NOW() - INTERVAL '20 minutes', '127.0.0.1', 0,
                        {scope_sql}, :rpm, {model_sql}, ARRAY['OPENAI','GOOGLE','COHERE','MISTRAL']::text[],
                        NOW() - INTERVAL '25 days', NOW(),
                        CASE WHEN :status = 'REVOKED' THEN NOW() - INTERVAL '3 days' ELSE NULL END
                    )
                    ON CONFLICT (key_hash) DO UPDATE SET name = EXCLUDED.name, status = EXCLUDED.status
                    RETURNING id::text
                    """,
                    ws=ws_id,
                    admin=admin_id,
                    name=key_name,
                    key_hash=f"demo-{slug}-{name}",
                    prefix=f"sr_demo_{slug[:4]}",
                    status=status,
                    rpm=rpm,
                )
                ids.append(key_id)
            key_ids[slug] = ids

        prompt_sql = "ARRAY[" + ", ".join(_q(item) for item in PROMPTS) + "]"
        for slug, count in [(MAIN_SLUG, MAIN_REQUESTS), *[(item[0], OTHER_REQUESTS) for item in WORKSPACES]]:
            if slug == "acme-enterprise":
                continue
            await _exec(
                session,
                f"""
                INSERT INTO requests (
                    id, trace_id, workspace_id, api_key_id, model_registry_id, status,
                    prompt, system_prompt, requested_model, response, finish_reason,
                    input_tokens, output_tokens, total_tokens,
                    actual_cost_usd, baseline_cost_usd, savings_usd,
                    total_latency_ms, provider_latency_ms, cache_latency_ms,
                    cache_hit, cache_similarity_score,
                    complexity_level, retry_count, fallback_used, streaming_enabled,
                    client_ip, user_agent, error_code, error_message, created_at, updated_at
                )
                SELECT
                    gen_random_uuid(),
                    gen_random_uuid(),
                    {_q(workspace_ids[slug])}::uuid,
                    ({_uuid_array(key_ids[slug])})[1 + ((gs - 1) % {len(key_ids[slug])})],
                    m.id,
                    s.status,
                    ({prompt_sql})[1 + ((gs - 1) % {len(PROMPTS)})],
                    '{MARKER}',
                    m.model_id,
                    CASE WHEN s.status::text IN ('FAILED', 'RATE_LIMITED', 'BUDGET_EXCEEDED') THEN NULL
                         ELSE 'Demo response for ' || m.model_id || '.' END,
                    CASE WHEN s.status::text = 'COMPLETED' THEN 'stop' WHEN s.status::text = 'CACHED' THEN 'cache' ELSE NULL END,
                    s.input_tokens, s.output_tokens, s.input_tokens + s.output_tokens,
                    CASE WHEN s.status::text IN ('CACHED', 'FAILED', 'RATE_LIMITED', 'BUDGET_EXCEEDED') THEN 0 ELSE s.raw_cost END,
                    CASE WHEN s.status::text IN ('FAILED', 'RATE_LIMITED', 'BUDGET_EXCEEDED') THEN 0 ELSE s.raw_cost * 2.6 END,
                    CASE WHEN s.status::text IN ('FAILED', 'RATE_LIMITED', 'BUDGET_EXCEEDED') THEN 0
                         WHEN s.status::text = 'CACHED' THEN s.raw_cost ELSE s.raw_cost * 1.6 END,
                    s.latency,
                    CASE WHEN s.status::text = 'CACHED' THEN 12 ELSE s.latency - 30 END,
                    CASE WHEN s.status::text = 'CACHED' THEN 18 ELSE NULL END,
                    s.status::text = 'CACHED',
                    CASE WHEN s.status::text = 'CACHED' THEN 0.94 + ((gs % 5) * 0.01) ELSE NULL END,
                    s.complexity,
                    CASE WHEN gs % 20 = 0 THEN 1 ELSE 0 END,
                    gs % 12 = 0 AND s.status::text = 'COMPLETED',
                    gs % 3 = 0,
                    '10.0.' || ((gs % 50) + 1)::text || '.' || ((gs % 200) + 1)::text,
                    'smartroute-demo/1.0',
                    CASE s.status::text
                        WHEN 'FAILED' THEN 'provider_timeout'
                        WHEN 'RATE_LIMITED' THEN 'rate_limited'
                        WHEN 'BUDGET_EXCEEDED' THEN 'budget_exceeded'
                        ELSE NULL
                    END,
                    CASE s.status::text
                        WHEN 'FAILED' THEN 'Upstream provider timed out'
                        WHEN 'RATE_LIMITED' THEN 'Key rate limit reached'
                        WHEN 'BUDGET_EXCEEDED' THEN 'Monthly budget reached'
                        ELSE NULL
                    END,
                    s.created_at,
                    s.created_at
                FROM generate_series(1, {count}) AS gs
                CROSS JOIN (SELECT count(*)::int AS c FROM model_registry WHERE is_enabled) mc
                JOIN (
                    SELECT id, model_id, input_cost_per_million, output_cost_per_million,
                           row_number() OVER (ORDER BY provider, model_id) - 1 AS n
                    FROM model_registry WHERE is_enabled
                ) m ON m.n = (gs - 1) % mc.c
                CROSS JOIN LATERAL (
                    SELECT
                        CASE
                            WHEN gs % 50 = 0 THEN 'BUDGET_EXCEEDED'::"RequestStatus"
                            WHEN gs % 25 = 0 THEN 'RATE_LIMITED'::"RequestStatus"
                            WHEN gs % 17 = 0 THEN 'FAILED'::"RequestStatus"
                            WHEN gs % 5 = 0 THEN 'CACHED'::"RequestStatus"
                            ELSE 'COMPLETED'::"RequestStatus"
                        END AS status,
                        80 + (gs % 1800) AS input_tokens,
                        40 + (gs % 700) AS output_tokens,
                        120 + (gs % 2200) AS latency,
                        CASE
                            WHEN gs % 3 = 0 THEN 'SIMPLE'::"ComplexityLevel"
                            WHEN gs % 3 = 1 THEN 'MEDIUM'::"ComplexityLevel"
                            ELSE 'COMPLEX'::"ComplexityLevel"
                        END AS complexity,
                        NOW() - ((gs % 30) * INTERVAL '1 day') - (((gs * 97) % 82000) * INTERVAL '1 second') AS created_at,
                        (
                            (80 + (gs % 1800)) * m.input_cost_per_million
                            + (40 + (gs % 700)) * m.output_cost_per_million
                        ) / 1000000.0 AS raw_cost
                ) s
                """,
            )

        await _exec(
            session,
            """
            INSERT INTO provider_logs (
                id, request_id, model_registry_id, attempt_number, status_code, success,
                error_code, error_message, input_tokens, output_tokens, cost_usd, latency_ms, ttfb_ms, created_at
            )
            SELECT gen_random_uuid(), r.id, r.model_registry_id, 1,
                   CASE WHEN r.status::text = 'FAILED' THEN 504 ELSE 200 END,
                   r.status::text <> 'FAILED',
                   r.error_code, r.error_message, r.input_tokens, r.output_tokens,
                   r.actual_cost_usd, r.provider_latency_ms, GREATEST(r.provider_latency_ms - 40, 20), r.created_at
            FROM requests r
            WHERE r.system_prompt = :marker AND r.status::text <> 'CACHED' AND r.model_registry_id IS NOT NULL
            """,
            marker=MARKER,
        )
        await _exec(
            session,
            """
            INSERT INTO routing_decisions (
                id, request_id, model_registry_id, strategy, complexity_level, complexity_score,
                candidate_models, selection_reason, estimated_cost_usd, decision_latency_ms, created_at
            )
            SELECT gen_random_uuid(), r.id, r.model_registry_id, 'COST_OPTIMIZED'::"LoadBalancingStrategy",
                   r.complexity_level, 0.42,
                   jsonb_build_array(jsonb_build_object('model', r.requested_model)),
                   'Lowest estimated cost among healthy models',
                   COALESCE(r.actual_cost_usd, 0), 6, r.created_at
            FROM requests r
            WHERE r.system_prompt = :marker AND r.model_registry_id IS NOT NULL AND r.complexity_level IS NOT NULL
            """,
            marker=MARKER,
        )
        await _exec(
            session,
            """
            INSERT INTO fallback_events (
                id, request_id, failed_provider, failed_model_id, fallback_provider, fallback_model_id,
                failure_reason, failure_status_code, fallback_latency_ms, success, created_at
            )
            SELECT gen_random_uuid(), r.id, 'ANTHROPIC'::"ProviderName", 'claude-3-5-sonnet',
                   'OPENAI'::"ProviderName", 'gpt-4o-mini',
                   'upstream_timeout', 504, 380, true, r.created_at
            FROM requests r
            WHERE r.system_prompt = :marker AND r.fallback_used
            """,
            marker=MARKER,
        )

        for slug in workspace_ids:
            await _exec(
                session,
                """
                DELETE FROM spending_analytics
                WHERE workspace_id = CAST(:ws AS uuid) AND date >= CURRENT_DATE - 31
                """,
                ws=workspace_ids[slug],
            )
            await _exec(
                session,
                """
                INSERT INTO spending_analytics (
                    id, workspace_id, date, provider,
                    total_requests, successful_requests, failed_requests, cached_requests,
                    total_input_tokens, total_output_tokens,
                    actual_cost_usd, baseline_cost_usd, total_savings_usd,
                    cache_savings_usd, routing_savings_usd,
                    avg_latency_ms, p50_latency_ms, p95_latency_ms, p99_latency_ms,
                    cache_hit_rate, retry_rate, fallback_rate, error_rate, created_at, updated_at
                )
                SELECT gen_random_uuid(), r.workspace_id, r.created_at::date, NULL,
                       count(*),
                       count(*) FILTER (WHERE r.status::text IN ('COMPLETED', 'CACHED')),
                       count(*) FILTER (WHERE r.status::text = 'FAILED'),
                       count(*) FILTER (WHERE r.status::text = 'CACHED'),
                       COALESCE(sum(r.input_tokens), 0),
                       COALESCE(sum(r.output_tokens), 0),
                       COALESCE(sum(r.actual_cost_usd), 0),
                       COALESCE(sum(r.baseline_cost_usd), 0),
                       COALESCE(sum(r.savings_usd), 0),
                       COALESCE(sum(r.savings_usd) FILTER (WHERE r.cache_hit), 0),
                       COALESCE(sum(r.savings_usd) FILTER (WHERE NOT r.cache_hit), 0),
                       avg(r.total_latency_ms),
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY r.total_latency_ms),
                       percentile_cont(0.95) WITHIN GROUP (ORDER BY r.total_latency_ms),
                       percentile_cont(0.99) WITHIN GROUP (ORDER BY r.total_latency_ms),
                       avg(CASE WHEN r.cache_hit THEN 1 ELSE 0 END),
                       avg(CASE WHEN r.retry_count > 0 THEN 1 ELSE 0 END),
                       avg(CASE WHEN r.fallback_used THEN 1 ELSE 0 END),
                       avg(CASE WHEN r.status::text = 'FAILED' THEN 1 ELSE 0 END),
                       NOW(), NOW()
                FROM requests r
                WHERE r.workspace_id = CAST(:ws AS uuid)
                  AND r.created_at >= NOW() - INTERVAL '31 days'
                GROUP BY r.workspace_id, r.created_at::date
                """,
                ws=workspace_ids[slug],
            )

        await _exec(
            session,
            """
            INSERT INTO usage_metrics (id, workspace_id, metric_name, metric_value, labels, recorded_at)
            SELECT gen_random_uuid(), s.workspace_id, metric.name, metric.value,
                   '{"source":"demo"}'::json, s.date::timestamp + TIME '12:00'
            FROM spending_analytics s
            CROSS JOIN LATERAL (
                VALUES
                    ('request_count', s.total_requests::float),
                    ('request_cost_usd', s.actual_cost_usd),
                    ('request_latency_ms', COALESCE(s.avg_latency_ms, 0))
            ) AS metric(name, value)
            WHERE s.workspace_id = CAST(:ws AS uuid)
            """,
            ws=workspace_id,
        )
        await _exec(
            session,
            """
            INSERT INTO cache_entries (
                id, workspace_id, prompt_hash, prompt, response, model_id, provider,
                input_tokens, output_tokens, cost_usd, hit_count, total_savings_usd,
                expires_at, last_hit_at, created_at, updated_at
            )
            SELECT gen_random_uuid(), CAST(:ws AS uuid), 'demo-' || gs::text,
                   prompts.prompt, 'Cached demo answer ' || gs::text, 'gpt-4o-mini', 'OPENAI'::"ProviderName",
                   120 + gs, 80 + gs, 0.0004, 12 + gs, 0.004 * gs,
                   NOW() + INTERVAL '7 days', NOW() - (gs || ' hours')::interval,
                   NOW() - INTERVAL '6 days', NOW()
            FROM generate_series(1, 36) gs
            CROSS JOIN LATERAL (
                SELECT (ARRAY[
                    'Summarize this support thread into three action items.',
                    'Write a SQL query for monthly revenue by plan.',
                    'Explain this stack trace and suggest a fix.'
                ])[1 + ((gs - 1) % 3)] AS prompt
            ) prompts
            """,
            ws=workspace_id,
        )

        await _exec(
            session,
            """
            UPDATE api_keys k
            SET request_count = stats.n, last_used_at = stats.last_used
            FROM (
                SELECT api_key_id, count(*) AS n, max(created_at) AS last_used
                FROM requests WHERE system_prompt = :marker
                GROUP BY api_key_id
            ) stats
            WHERE k.id = stats.api_key_id
            """,
            marker=MARKER,
        )
        await _exec(
            session,
            """
            UPDATE model_registry m
            SET avg_latency_ms = stats.avg_latency,
                p95_latency_ms = stats.p95,
                success_rate = stats.success_rate,
                updated_at = NOW()
            FROM (
                SELECT model_registry_id,
                       avg(total_latency_ms) AS avg_latency,
                       percentile_cont(0.95) WITHIN GROUP (ORDER BY total_latency_ms) AS p95,
                       avg(CASE WHEN status IN ('COMPLETED', 'CACHED') THEN 1.0 ELSE 0 END) AS success_rate
                FROM requests
                WHERE model_registry_id IS NOT NULL
                GROUP BY model_registry_id
            ) stats
            WHERE m.id = stats.model_registry_id
            """,
        )

        month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        await _exec(
            session,
            """
            UPDATE budgets
            SET current_spend = ROUND((limit_usd * 0.74)::numeric, 2),
                updated_at = NOW()
            WHERE workspace_id = CAST(:ws AS uuid) AND name = 'Monthly Budget'
            """,
            ws=workspace_id,
        )
        await _exec(
            session,
            """
            INSERT INTO budgets (
                id, workspace_id, name, limit_usd, period, current_spend,
                period_start_at, period_end_at, is_active, alert_at_80, alert_at_90, block_at_100,
                created_at, updated_at
            ) VALUES (
                gen_random_uuid(), CAST(:ws AS uuid), 'Demo research weekly', 25, 'WEEKLY'::"BudgetPeriod", 22.8,
                date_trunc('week', NOW()), date_trunc('week', NOW()) + INTERVAL '7 days', true, true, true, true,
                NOW() - INTERVAL '10 days', NOW()
            )
            """,
            ws=workspace_id,
        )
        await _exec(
            session,
            """
            INSERT INTO budget_alerts (
                id, workspace_id, budget_id, severity, status, threshold, spend_at_alert, message, sent_at, created_at
            )
            SELECT gen_random_uuid(), b.workspace_id, b.id, 'WARNING'::"AlertSeverity", 'SENT'::"AlertStatus",
                   0.8, b.current_spend, 'Demo budget crossed 80%', NOW() - INTERVAL '1 day', NOW() - INTERVAL '1 day'
            FROM budgets b
            WHERE b.workspace_id = CAST(:ws AS uuid)
            """,
            ws=workspace_id,
        )

        notes = [
            ("BUDGET_WARNING", "Budget at 74%", "Monthly budget is at 74% of the limit.", False),
            ("BUDGET_CRITICAL", "Research budget at 91%", "Demo research weekly is close to its cap.", False),
            ("ANOMALY_DETECTED", "Cost spike on gpt-4o", "Cost per request is 3.4× the 7-day average.", False),
            ("ANOMALY_DETECTED", "Latency spike", "p95 latency rose above 2.1s for Gemini Flash.", True),
            ("ANOMALY_DETECTED", "Error rate jump", "Failed requests hit 6% in the last hour.", False),
            ("PROVIDER_DEGRADED", "Anthropic degraded", "Claude responses are slower than the baseline.", False),
            ("PROVIDER_DOWN", "Anthropic Opus unavailable", "Health check failed for the Opus model.", True),
            ("PROVIDER_RECOVERED", "Cohere recovered", "Command R is healthy again.", True),
            ("CIRCUIT_BREAKER_OPEN", "Circuit opened", "Mistral circuit opened after repeated timeouts.", False),
            ("CIRCUIT_BREAKER_CLOSED", "Circuit closed", "Mistral circuit closed after successful probes.", True),
            ("RATE_LIMIT_EXCEEDED", "CI key rate limited", "Demo · CI exceeded its request limit.", True),
            ("API_KEY_EXPIRING", "CI key expired", "Demo · CI is expired and no longer accepts traffic.", False),
        ]
        for index, (kind, title, body, read) in enumerate(notes):
            await _exec(
                session,
                """
                INSERT INTO notifications (id, workspace_id, user_id, type, title, body, metadata, read_at, created_at)
                VALUES (
                    gen_random_uuid(), CAST(:ws AS uuid), CAST(:user_id AS uuid), CAST(:kind AS "NotificationType"),
                    :title, :body, '{"source":"demo"}'::json,
                    CASE WHEN :read THEN NOW() - INTERVAL '3 hours' ELSE NULL END,
                    NOW() - (:hours || ' hours')::interval
                )
                """,
                ws=workspace_id,
                user_id=admin_id,
                kind=kind,
                title=title,
                body=body,
                read=read,
                hours=str(index * 5 + 1),
            )

        actions = [
            "USER_LOGIN", "API_KEY_CREATED", "API_KEY_ROTATED", "API_KEY_REVOKED",
            "MEMBER_ADDED", "MEMBER_ROLE_CHANGED", "BUDGET_UPDATED", "BUDGET_ALERT_SENT",
            "ROUTING_CONFIG_CHANGED", "SETTINGS_UPDATED", "WEBHOOK_CREATED", "PROVIDER_ENABLED",
        ]
        for index, action in enumerate(actions):
            await _exec(
                session,
                """
                INSERT INTO audit_logs (id, workspace_id, user_id, action, resource_type, resource_id, metadata, ip_address, user_agent, created_at)
                VALUES (
                    gen_random_uuid(), CAST(:ws AS uuid), CAST(:user_id AS uuid), CAST(:action AS "AuditAction"),
                    'demo', NULL, '{"source":"demo"}'::json, '127.0.0.1', 'smartroute-demo/1.0',
                    NOW() - (:hours || ' hours')::interval
                )
                """,
                ws=workspace_id,
                user_id=admin_id,
                action=action,
                hours=str(index * 8 + 2),
            )

        webhook_id = await _one(
            session,
            """
            INSERT INTO webhooks (
                id, workspace_id, name, url, signing_secret, events, status, failure_count,
                last_triggered_at, created_at, updated_at
            ) VALUES (
                gen_random_uuid(), CAST(:ws AS uuid), 'Demo spend alerts', 'https://example.com/smartroute/hooks',
                'whsec_demo_local_only', ARRAY['budget.warning','anomaly.detected','provider.degraded'],
                'ACTIVE'::"WebhookStatus", 0, NOW() - INTERVAL '2 hours', NOW() - INTERVAL '12 days', NOW()
            ) RETURNING id::text
            """,
            ws=workspace_id,
        )
        await _exec(
            session,
            """
            INSERT INTO webhooks (
                id, workspace_id, name, url, signing_secret, events, status, failure_count,
                last_triggered_at, created_at, updated_at
            ) VALUES (
                gen_random_uuid(), CAST(:ws AS uuid), 'Demo failed endpoint', 'https://example.com/smartroute/down',
                'whsec_demo_failed', ARRAY['budget.critical'], 'FAILED'::"WebhookStatus", 8,
                NOW() - INTERVAL '1 day', NOW() - INTERVAL '9 days', NOW()
            )
            """,
            ws=workspace_id,
        )
        for index, (event, status, code) in enumerate(
            [
                ("budget.warning", "DELIVERED", 200),
                ("anomaly.detected", "DELIVERED", 200),
                ("provider.degraded", "FAILED", 500),
                ("budget.warning", "DELIVERED", 204),
                ("anomaly.detected", "RETRYING", None),
            ]
        ):
            await _exec(
                session,
                """
                INSERT INTO webhook_deliveries (
                    id, webhook_id, workspace_id, event, payload, response_status, response_body,
                    status, attempts, latency_ms, delivered_at, created_at
                ) VALUES (
                    gen_random_uuid(), CAST(:webhook AS uuid), CAST(:ws AS uuid), CAST(:event AS text),
                    jsonb_build_object('source', 'demo', 'event', CAST(:event AS text)),
                    CAST(:code AS int), 'demo', CAST(:status AS "WebhookDeliveryStatus"),
                    :attempts, 140, CASE WHEN :status = 'DELIVERED' THEN NOW() - INTERVAL '1 hour' ELSE NULL END,
                    NOW() - (:hours || ' hours')::interval
                )
                """,
                webhook=webhook_id,
                ws=workspace_id,
                event=event,
                code=code,
                status=status,
                attempts=1 if status == "DELIVERED" else 3,
                hours=str(index * 6 + 1),
            )

        await _exec(
            session,
            """
            INSERT INTO circuit_breaker_events (
                id, provider, model_id, from_state, to_state, reason, failure_count, success_count, resolved_at, created_at
            ) VALUES
                (gen_random_uuid(), 'MISTRAL'::"ProviderName", 'mistral-small-latest', 'CLOSED'::"CircuitBreakerState", 'OPEN'::"CircuitBreakerState", 'demo: timeout burst', 5, 0, NULL, NOW() - INTERVAL '6 hours'),
                (gen_random_uuid(), 'MISTRAL'::"ProviderName", 'mistral-small-latest', 'OPEN'::"CircuitBreakerState", 'HALF_OPEN'::"CircuitBreakerState", 'demo: probe window', 5, 1, NULL, NOW() - INTERVAL '4 hours'),
                (gen_random_uuid(), 'MISTRAL'::"ProviderName", 'mistral-small-latest', 'HALF_OPEN'::"CircuitBreakerState", 'CLOSED'::"CircuitBreakerState", 'demo: probes succeeded', 5, 3, NOW() - INTERVAL '3 hours', NOW() - INTERVAL '3 hours'),
                (gen_random_uuid(), 'ANTHROPIC'::"ProviderName", 'claude-3-5-sonnet', 'CLOSED'::"CircuitBreakerState", 'OPEN'::"CircuitBreakerState", 'demo: no api key', 4, 0, NULL, NOW() - INTERVAL '2 hours'),
                (gen_random_uuid(), 'GOOGLE'::"ProviderName", 'gemini-2.0-flash', 'CLOSED'::"CircuitBreakerState", 'OPEN'::"CircuitBreakerState", 'demo: latency spike', 6, 0, NOW() - INTERVAL '30 minutes', NOW() - INTERVAL '90 minutes'),
                (gen_random_uuid(), 'GOOGLE'::"ProviderName", 'gemini-2.0-flash', 'OPEN'::"CircuitBreakerState", 'CLOSED'::"CircuitBreakerState", 'demo: recovered', 6, 4, NOW() - INTERVAL '20 minutes', NOW() - INTERVAL '20 minutes')
            """,
        )
        await _exec(session, "DELETE FROM provider_health WHERE checked_at > NOW() - INTERVAL '6 minutes'")
        await _exec(
            session,
            """
            INSERT INTO provider_health (id, model_registry_id, status, latency_ms, status_code, error_message, checked_at)
            SELECT gen_random_uuid(), id,
                   CASE
                       WHEN provider = 'ANTHROPIC' THEN 'DEGRADED'::"AvailabilityStatus"
                       WHEN provider = 'OLLAMA' THEN 'DEGRADED'::"AvailabilityStatus"
                       ELSE 'AVAILABLE'::"AvailabilityStatus"
                   END,
                   CASE WHEN provider = 'ANTHROPIC' THEN 1800 WHEN provider = 'OLLAMA' THEN 900 ELSE 280 + (row_number() OVER () * 15) END,
                   CASE WHEN provider IN ('ANTHROPIC', 'OLLAMA') THEN 503 ELSE 200 END,
                   CASE WHEN provider IN ('ANTHROPIC', 'OLLAMA') THEN 'demo' ELSE NULL END,
                   NOW() - ((row_number() OVER ()) || ' seconds')::interval
            FROM model_registry
            WHERE is_enabled
            """,
        )
        for service, status, latency in (
            ("api", "ok", 12),
            ("postgres", "ok", 4),
            ("redis", "ok", 2),
            ("workers", "ok", 8),
        ):
            await _exec(
                session,
                """
                INSERT INTO health_checks (id, service, status, latency_ms, details, checked_at)
                VALUES (gen_random_uuid(), :service, :status, :latency, '{"source":"demo"}'::json, NOW())
                """,
                service=service,
                status=status,
                latency=latency,
            )

        totals = await session.execute(
            text(
                """
                SELECT
                    (SELECT count(*) FROM requests WHERE system_prompt = :marker) AS requests,
                    (SELECT count(*) FROM users WHERE email LIKE '%@demo.smartroute.dev') AS users,
                    (SELECT count(*) FROM workspaces WHERE slug IN ('northwind-analytics','helix-support','orbit-labs','paused-sandbox')) AS workspaces
                """
            ),
            {"marker": MARKER},
        )
        row = totals.one()
        await session.commit()

    now = datetime.now(UTC).isoformat()
    for email, role in (
        ("samira@demo.smartroute.dev", "MEMBER"),
        ("dev@demo.smartroute.dev", "VIEWER"),
        ("finance@demo.smartroute.dev", "ADMIN"),
    ):
        await store_invite(
            workspace_id,
            f"demo-{email.split('@')[0]}",
            {"email": email, "role": role, "invitedBy": admin_id, "invitedAt": now},
        )

    print(f"requests={row.requests} demo_users={row.users} extra_workspaces={row.workspaces}")


if __name__ == "__main__":
    asyncio.run(seed())
