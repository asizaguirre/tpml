# =========================================================================
# Context Store - Versioned Business Context
# =========================================================================

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, date, timezone
from typing import Any, Dict, List, Optional

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class ContextVersion:
    """A versioned business context snapshot."""
    version: str
    previous_version: Optional[str]
    valid_for_date: date
    status: str  # ACTIVE, SUPERSEDED, ROLLED_BACK
    catalog: Dict[str, Any]
    pricing: Dict[str, Any]
    scripts: Dict[str, Any]
    creative_angles: Dict[str, Any]
    payment_rules: Dict[str, Any]
    campaign_params: Dict[str, Any]
    guardrails: Dict[str, Any]
    changelog: Dict[str, Any]
    created_at: datetime
    created_by: Optional[str] = None


class ContextStore:
    """Stores and retrieves versioned business contexts."""

    def __init__(self, pool=None, redis=None):
        self.pool = pool
        self.redis = redis
        self._cache: Dict[str, ContextVersion] = {}

    async def get(self, version: str) -> Optional[ContextVersion]:
        """Get context by version."""
        # Check cache
        if version in self._cache:
            return self._cache[version]

        # Check redis
        if self.redis:
            cached = await self.redis.get(f"context:{version}")
            if cached:
                data = json.loads(cached)
                ctx = ContextVersion(**data)
                self._cache[version] = ctx
                return ctx

        # Check database
        if self.pool:
            ctx = await self._load_from_db(version)
            if ctx:
                self._cache[version] = ctx
                if self.redis:
                    await self.redis.setex(f"context:{version}", 3600, json.dumps(ctx.__dict__, default=str))
                return ctx

        return None

    async def get_active(self) -> Optional[ContextVersion]:
        """Get the currently active context."""
        if self.pool:
            async with self.pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT bc.* FROM business_contexts bc
                        JOIN active_context_pointer acp ON acp.current_version = bc.context_version
                        WHERE acp.id = 1
                    """)
                    row = await cur.fetchone()
                    if row:
                        return self._row_to_context(row)
        return None

    async def get_latest(self) -> Optional[ContextVersion]:
        """Get the latest context version."""
        if self.pool:
            async with self.pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT * FROM business_contexts
                        WHERE status = 'ACTIVE'
                        ORDER BY created_at DESC
                        LIMIT 1
                    """)
                    row = await cur.fetchone()
                    if row:
                        return self._row_to_context(row)
        return None

    async def get_for_date(self, target_date: date) -> Optional[ContextVersion]:
        """Get context valid for a specific date."""
        if self.pool:
            async with self.pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT * FROM business_contexts
                        WHERE valid_for_date <= %s
                        AND status IN ('ACTIVE', 'SUPERSEDED')
                        ORDER BY valid_for_date DESC
                        LIMIT 1
                    """, (target_date,))
                    row = await cur.fetchone()
                    if row:
                        return self._row_to_context(row)
        return None

    async def list_versions(
        self,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None
    ) -> List[ContextVersion]:
        """List context versions."""
        if not self.pool:
            return []

        query = "SELECT * FROM business_contexts"
        params = []

        if status:
            query += " WHERE status = %s"
            params.append(status)

        query += " ORDER BY created_at DESC LIMIT %s OFFSET %s"
        params.extend([limit, offset])

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, params)
                rows = await cur.fetchall()
                return [self._row_to_context(row) for row in rows]

    async def save(self, context: ContextVersion) -> ContextVersion:
        """Save a new context version."""
        if not self.pool:
            raise RuntimeError("Database pool required for saving context")

        async with self.pool.connection() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute("""
                        INSERT INTO business_contexts (
                            context_version, previous_version, valid_for_date, status,
                            snapshot_ads_state, context_payload, created_at, created_by
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (context_version) DO UPDATE SET
                            previous_version = EXCLUDED.previous_version,
                            valid_for_date = EXCLUDED.valid_for_date,
                            status = EXCLUDED.status,
                            snapshot_ads_state = EXCLUDED.snapshot_ads_state,
                            context_payload = EXCLUDED.context_payload,
                            created_by = EXCLUDED.created_by
                        RETURNING *
                    """, (
                        context.version,
                        context.previous_version,
                        context.valid_for_date,
                        context.status,
                        json.dumps({}),
                        json.dumps({
                            "catalog": context.catalog,
                            "pricing": context.pricing,
                            "scripts": context.scripts,
                            "creative_angles": context.creative_angles,
                            "payment_rules": context.payment_rules,
                            "campaign_params": context.campaign_params,
                            "guardrails": context.guardrails,
                            "changelog": context.changelog,
                        }),
                        context.created_at,
                        context.created_by,
                    ))

        # Invalidate cache
        self._cache.pop(context.version, None)
        if self.redis:
            await self.redis.delete(f"context:{context.version}")

        logger.info("context_saved", version=context.version, status=context.status)
        return context

    def _row_to_context(self, row: Dict[str, Any]) -> ContextVersion:
        """Convert database row to ContextVersion."""
        payload = row.get("context_payload", {})
        if isinstance(payload, str):
            payload = json.loads(payload)

        return ContextVersion(
            version=row["context_version"],
            previous_version=row.get("previous_version"),
            valid_for_date=row["valid_for_date"],
            status=row["status"],
            catalog=payload.get("catalog", {}),
            pricing=payload.get("pricing", {}),
            scripts=payload.get("scripts", {}),
            creative_angles=payload.get("creative_angles", {}),
            payment_rules=payload.get("payment_rules", {}),
            campaign_params=payload.get("campaign_params", {}),
            guardrails=payload.get("guardrails", {}),
            changelog=payload.get("changelog", {}),
            created_at=row["created_at"],
            created_by=row.get("created_by"),
        )

    async def _load_from_db(self, version: str) -> Optional[ContextVersion]:
        """Load context from database."""
        if not self.pool:
            return None

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT * FROM business_contexts WHERE context_version = %s",
                    (version,)
                )
                row = await cur.fetchone()
                if row:
                    return self._row_to_context(row)
        return None