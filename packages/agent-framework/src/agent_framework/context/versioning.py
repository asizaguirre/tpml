# =========================================================================
# Context Versioning - Atomic Publish & Rollback
# =========================================================================

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional

import structlog

from .store import ContextStore, ContextVersion

logger = structlog.get_logger(__name__)


@dataclass
class PublishResult:
    """Result of a context publish operation."""
    published: bool
    version: str
    previous_version: Optional[str]
    restored_snapshot: Optional[Dict[str, Any]] = None


@dataclass
class RollbackResult:
    """Result of a context rollback operation."""
    rolled_back: bool
    failed_version: str
    restored_version: str
    snapshot_ads_state: Dict[str, Any]
    restored_context: Dict[str, Any]
    rolled_back_at: datetime


class VersionManager:
    """Manages context version lifecycle."""

    def __init__(self, context_store: ContextStore, pool=None):
        self.context_store = context_store
        self.pool = pool

    async def create_version(
        self,
        version: str,
        previous_version: Optional[str],
        valid_for_date: date,
        context_payload: Dict[str, Any],
        snapshot_ads_state: Dict[str, Any],
        created_by: Optional[str] = None,
    ) -> ContextVersion:
        """Create a new context version."""
        # Extract sections from payload
        catalog = context_payload.get("catalog", {})
        pricing = context_payload.get("pricing", {})
        scripts = context_payload.get("scripts", {})
        creative_angles = context_payload.get("creative_angles", {})
        payment_rules = context_payload.get("payment_rules", {})
        campaign_params = context_payload.get("campaign_params", {})
        guardrails = context_payload.get("guardrails", {})
        changelog = context_payload.get("changelog", {})

        context = ContextVersion(
            version=version,
            previous_version=previous_version,
            valid_for_date=valid_for_date,
            status="ACTIVE",
            catalog=catalog,
            pricing=pricing,
            scripts=scripts,
            creative_angles=creative_angles,
            payment_rules=payment_rules,
            campaign_params=campaign_params,
            guardrails=guardrails,
            changelog=changelog,
            created_at=datetime.now(timezone.utc),
            created_by=created_by,
        )

        return await self.context_store.save(context)

    async def supersede_previous(self, previous_version: str, new_version: str) -> bool:
        """Mark previous version as superseded."""
        if not self.pool:
            return False

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    UPDATE business_contexts
                    SET status = 'SUPERSEDED'
                    WHERE context_version = %s
                      AND context_version <> %s
                      AND status = 'ACTIVE'
                """, (previous_version, new_version))

                # Also update pointer
                await cur.execute("""
                    INSERT INTO active_context_pointer (id, current_version, updated_at)
                    VALUES (1, %s, NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        current_version = EXCLUDED.current_version,
                        updated_at = NOW()
                """, (new_version,))

        return True


class AtomicPublisher:
    """Handles atomic context publication with rollback capability."""

    def __init__(self, context_store: ContextStore, version_manager: VersionManager, pool=None):
        self.context_store = context_store
        self.version_manager = version_manager
        self.pool = pool

    async def publish(
        self,
        version: str,
        previous_version: Optional[str],
        valid_for_date: date,
        context_payload: Dict[str, Any],
        snapshot_ads_state: Dict[str, Any],
        created_by: Optional[str] = None,
    ) -> PublishResult:
        """Atomically publish a new context version."""
        if not self.pool:
            raise RuntimeError("Database pool required for atomic publish")

        try:
            async with self.pool.connection() as conn:
                async with conn.transaction():
                    # 1. Insert new context
                    async with conn.cursor() as cur:
                        await cur.execute("""
                            INSERT INTO business_contexts (
                                context_version, previous_version, valid_for_date, status,
                                snapshot_ads_state, context_payload, created_at, created_by
                            ) VALUES (%s, %s, %s, 'ACTIVE', %s::jsonb, %s::jsonb, NOW(), %s)
                            ON CONFLICT (context_version) DO UPDATE SET
                                previous_version = EXCLUDED.previous_version,
                                valid_for_date = EXCLUDED.valid_for_date,
                                status = 'ACTIVE',
                                snapshot_ads_state = EXCLUDED.snapshot_ads_state,
                                context_payload = EXCLUDED.context_payload,
                                created_by = EXCLUDED.created_by
                            RETURNING context_version
                        """, (
                            version,
                            previous_version,
                            valid_for_date,
                            json.dumps(snapshot_ads_state),
                            json.dumps(context_payload),
                            created_by,
                        ))
                        inserted = await cur.fetchone()

                    # 2. Supersede previous version
                    if previous_version:
                        async with conn.cursor() as cur:
                            await cur.execute("""
                                UPDATE business_contexts
                                SET status = 'SUPERSEDED'
                                WHERE context_version = %s
                                  AND context_version <> %s
                                  AND status = 'ACTIVE'
                            """, (previous_version, version))

                    # 3. Update active pointer atomically
                    async with conn.cursor() as cur:
                        await cur.execute("""
                            INSERT INTO active_context_pointer (id, current_version, updated_at)
                            VALUES (1, %s, NOW())
                            ON CONFLICT (id) DO UPDATE SET
                                current_version = EXCLUDED.current_version,
                                updated_at = NOW()
                            RETURNING current_version, updated_at
                        """, (version,))
                        pointer = await cur.fetchone()

            # Invalidate caches
            self.context_store._cache.pop(version, None)
            if previous_version:
                self.context_store._cache.pop(previous_version, None)

            logger.info("context_published_atomically",
                       version=version,
                       previous_version=previous_version,
                       active_pointer=pointer["current_version"])

            return PublishResult(
                published=True,
                version=inserted["context_version"],
                previous_version=previous_version,
            )

        except Exception as e:
            logger.error("atomic_publish_failed", version=version, error=str(e))
            raise

    async def rollback(self, reason: str = "Manual rollback") -> RollbackResult:
        """Atomically rollback to previous context version."""
        if not self.pool:
            raise RuntimeError("Database pool required for atomic rollback")

        async with self.pool.connection() as conn:
            async with conn.transaction():
                # 1. Get current active context
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT
                            bc.context_version AS failed_version,
                            bc.previous_version,
                            bc.snapshot_ads_state,
                            bc.context_payload
                        FROM active_context_pointer acp
                        JOIN business_contexts bc ON bc.context_version = acp.current_version
                        WHERE acp.id = 1
                        FOR UPDATE
                    """)
                    current_row = await cur.fetchone()

                    if not current_row:
                        raise ValueError("No active context pointer found")

                    failed_version = current_row["failed_version"]
                    previous_version = current_row["previous_version"]
                    snapshot_ads_state = current_row["snapshot_ads_state"]

                    if not previous_version:
                        raise ValueError("Cannot rollback: no previous_version on active context")

                # 2. Mark failed version as rolled back
                async with conn.cursor() as cur:
                    await cur.execute("""
                        UPDATE business_contexts
                        SET status = 'ROLLED_BACK'
                        WHERE context_version = %s
                    """, (failed_version,))

                # 3. Restore previous version as active
                async with conn.cursor() as cur:
                    await cur.execute("""
                        UPDATE business_contexts
                        SET status = 'ACTIVE'
                        WHERE context_version = %s
                        RETURNING context_payload
                    """, (previous_version,))
                    restored = await cur.fetchone()

                    if not restored:
                        raise ValueError(f"Previous context version '{previous_version}' not found")

                # 4. Update pointer
                async with conn.cursor() as cur:
                    await cur.execute("""
                        UPDATE active_context_pointer
                        SET current_version = %s, updated_at = NOW()
                        WHERE id = 1
                        RETURNING current_version, updated_at
                    """, (previous_version,))
                    pointer = await cur.fetchone()

        # Invalidate caches
        self.context_store._cache.pop(failed_version, None)
        self.context_store._cache.pop(previous_version, None)

        rolled_back_at = datetime.now(timezone.utc)

        logger.info("context_rolled_back_atomically",
                   failed_version=failed_version,
                   restored_version=previous_version,
                   reason=reason)

        return RollbackResult(
            rolled_back=True,
            failed_version=failed_version,
            restored_version=pointer["current_version"],
            snapshot_ads_state=snapshot_ads_state,
            restored_context=restored["context_payload"],
            rolled_back_at=rolled_back_at,
        )

    async def get_active_pointer(self) -> Optional[str]:
        """Get the currently active context version."""
        if not self.pool:
            return None

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT current_version FROM active_context_pointer WHERE id = 1"
                )
                row = await cur.fetchone()
                return row["current_version"] if row else None