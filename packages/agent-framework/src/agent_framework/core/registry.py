# =========================================================================
# Agent Registry
# =========================================================================

from __future__ import annotations

import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone

import structlog

from .base import AgentSpec, AgentConfig, AgentType

logger = structlog.get_logger(__name__)


class AgentRegistry:
    """Registry for managing agent specifications and versions."""

    def __init__(self, pool=None, redis=None):
        self.pool = pool
        self.redis = redis
        self._cache: Dict[str, AgentSpec] = {}
        self._versions: Dict[str, List[str]] = {}  # agent_base_id -> [versions]

    async def register(self, spec: AgentSpec) -> AgentSpec:
        """Register a new agent specification."""
        # Check if agent already exists
        existing = await self.get(spec.id)
        if existing and existing.version == spec.version:
            logger.warning("agent_already_registered", agent_id=spec.id, version=spec.version)
            return existing

        # Persist to database if pool available
        if self.pool:
            await self._persist(spec)

        # Update cache
        self._cache[spec.id] = spec

        # Track versions
        base_id = self._get_base_id(spec.id)
        if base_id not in self._versions:
            self._versions[base_id] = []
        if spec.version not in self._versions[base_id]:
            self._versions[base_id].append(spec.version)
            self._versions[base_id].sort()

        # Invalidate redis cache
        if self.redis:
            await self.redis.delete(f"agent:{spec.id}")
            await self.redis.delete(f"agent:base:{base_id}")

        logger.info("agent_registered", agent_id=spec.id, version=spec.version, type=spec.type)
        return spec

    async def get(self, agent_id: str) -> Optional[AgentSpec]:
        """Get agent by ID."""
        # Check cache first
        if agent_id in self._cache:
            return self._cache[agent_id]

        # Check redis
        if self.redis:
            cached = await self.redis.get(f"agent:{agent_id}")
            if cached:
                spec = AgentSpec.model_validate_json(cached)
                self._cache[agent_id] = spec
                return spec

        # Check database
        if self.pool:
            spec = await self._load_from_db(agent_id)
            if spec:
                self._cache[agent_id] = spec
                if self.redis:
                    await self.redis.setex(
                        f"agent:{agent_id}",
                        3600,
                        spec.model_dump_json()
                    )
                return spec

        return None

    async def get_latest(self, base_id: str) -> Optional[AgentSpec]:
        """Get latest version of an agent by base ID."""
        versions = self._versions.get(base_id, [])
        if not versions and self.pool:
            versions = await self._load_versions_from_db(base_id)

        if not versions:
            return None

        latest_version = versions[-1]
        full_id = f"{base_id}_{latest_version.replace('.', '_')}"
        return await self.get(full_id)

    async def list_by_type(self, agent_type: AgentType) -> List[AgentSpec]:
        """List all agents of a specific type."""
        results = []
        for spec in self._cache.values():
            if spec.type == agent_type:
                results.append(spec)

        if self.pool and not results:
            results = await self._load_by_type_from_db(agent_type)

        return results

    async def deprecate(self, agent_id: str) -> bool:
        """Mark an agent as deprecated."""
        spec = await self.get(agent_id)
        if not spec:
            return False

        spec.status = "deprecated"
        if self.pool:
            await self._update_status_in_db(agent_id, "deprecated")

        if self.redis:
            await self.redis.delete(f"agent:{agent_id}")

        self._cache[agent_id] = spec
        logger.info("agent_deprecated", agent_id=agent_id)
        return True

    def _get_base_id(self, agent_id: str) -> str:
        """Extract base ID from versioned agent ID."""
        parts = agent_id.rsplit("_", 2)
        if len(parts) == 3:
            return f"{parts[0]}_{parts[1]}"
        return agent_id

    async def _persist(self, spec: AgentSpec) -> None:
        """Persist agent to database."""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    INSERT INTO agents (id, name, type, version, system_prompt, tools, guardrails,
                                       knowledge_base, test_cases, status, parent_agent_id, created_by, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        type = EXCLUDED.type,
                        version = EXCLUDED.version,
                        system_prompt = EXCLUDED.system_prompt,
                        tools = EXCLUDED.tools,
                        guardrails = EXCLUDED.guardrails,
                        knowledge_base = EXCLUDED.knowledge_base,
                        test_cases = EXCLUDED.test_cases,
                        status = EXCLUDED.status,
                        parent_agent_id = EXCLUDED.parent_agent_id,
                        created_by = EXCLUDED.created_by,
                        updated_at = EXCLUDED.updated_at
                """, (
                    spec.id, spec.name, spec.type.value, spec.version, spec.system_prompt,
                    json.dumps(spec.tools), json.dumps(spec.guardrails),
                    json.dumps(spec.knowledge_base) if spec.knowledge_base else None,
                    json.dumps(spec.test_cases), spec.status, spec.parent_agent_id, spec.created_by,
                    datetime.now(timezone.utc), datetime.now(timezone.utc)
                ))

    async def _load_from_db(self, agent_id: str) -> Optional[AgentSpec]:
        """Load agent from database."""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT * FROM agents WHERE id = %s", (agent_id,))
                row = await cur.fetchone()
                if row:
                    return AgentSpec(
                        id=row["id"],
                        name=row["name"],
                        type=AgentType(row["type"]),
                        version=row["version"],
                        system_prompt=row["system_prompt"],
                        tools=row["tools"] or [],
                        guardrails=row["guardrails"] or {},
                        knowledge_base=row["knowledge_base"],
                        test_cases=row["test_cases"] or [],
                        status=row["status"],
                        parent_agent_id=row["parent_agent_id"],
                        created_by=row["created_by"],
                    )
        return None

    async def _load_versions_from_db(self, base_id: str) -> List[str]:
        """Load all versions for a base agent ID."""
        versions = []
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    SELECT version FROM agents
                    WHERE id LIKE %s
                    ORDER BY version
                """, (f"{base_id}_%",))
                rows = await cur.fetchall()
                versions = [row["version"] for row in rows]
        return versions

    async def _load_by_type_from_db(self, agent_type: AgentType) -> List[AgentSpec]:
        """Load agents by type from database."""
        results = []
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT * FROM agents WHERE type = %s AND status = 'active'", (agent_type.value,))
                rows = await cur.fetchall()
                for row in rows:
                    results.append(AgentSpec(
                        id=row["id"],
                        name=row["name"],
                        type=AgentType(row["type"]),
                        version=row["version"],
                        system_prompt=row["system_prompt"],
                        tools=row["tools"] or [],
                        guardrails=row["guardrails"] or {},
                        knowledge_base=row["knowledge_base"],
                        test_cases=row["test_cases"] or [],
                        status=row["status"],
                        parent_agent_id=row["parent_agent_id"],
                        created_by=row["created_by"],
                    ))
        return results

    async def _update_status_in_db(self, agent_id: str, status: str) -> None:
        """Update agent status in database."""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "UPDATE agents SET status = %s, updated_at = %s WHERE id = %s",
                    (status, datetime.now(timezone.utc), agent_id)
                )