# =========================================================================
# Guardrails Engine - Hard Limits Enforcement
# =========================================================================

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

import structlog

logger = structlog.get_logger(__name__)


def _q2(val: Decimal) -> Decimal:
    """Quantize to 2 decimal places."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class GuardrailConfig:
    """Configuration for guardrails."""
    min_net_margin_pct: Decimal = Decimal("25.00")
    max_daily_price_change_pct: Decimal = Decimal("15.00")
    max_daily_budget_shift_pct: Decimal = Decimal("25.00")
    max_new_agents_per_day: int = 2
    prohibited_claims: List[str] = field(default_factory=lambda: [
        "resultado garantido", "lucro certo", "dinheiro rápido", "ganhe dinheiro dormindo"
    ])
    max_discount_pct: Decimal = Decimal("20.00")
    max_installments: int = 12
    min_ltv_cac_ratio: Decimal = Decimal("3.00")


@dataclass
class GuardrailViolation:
    """Represents a guardrail violation."""
    guardrail_type: str
    message: str
    current_value: Any
    limit_value: Any
    enforcement: str  # block, alert, rollback
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GuardrailResult:
    """Result of guardrail check."""
    allowed: bool
    violations: List[GuardrailViolation] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class GuardrailsEngine:
    """Enforces hard limits on agent actions."""

    def __init__(self, config: Optional[GuardrailConfig] = None, pool=None):
        self.config = config or GuardrailConfig()
        self.pool = pool
        self._price_baselines: Dict[str, Decimal] = {}
        self._budget_baselines: Dict[str, Decimal] = {}

    async def check_pre_execution(
        self,
        agent_config: Any,
        input_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> GuardrailResult:
        """Check guardrails before agent execution."""
        violations = []
        warnings = []

        action = input_data.get("action", "")

        # Route to appropriate checks based on action
        if action in ("set_price", "create_checkout", "update_offer"):
            violations.extend(await self._check_price_limits(input_data, context))

        if action in ("set_daily_budget", "adjust_bid", "update_campaign"):
            violations.extend(await self._check_budget_limits(agent_config.id, input_data, context))

        if action in ("apply_discount", "change_offer", "create_promotion"):
            violations.extend(await self._check_margin_limits(input_data, context))

        if action in ("update_script", "update_creative", "change_angle"):
            violations.extend(await self._check_variation_limits(agent_config.id, input_data, context))

        if action == "create_agent":
            violations.extend(await self._check_agent_creation_limits(input_data))

        # Check prohibited claims in any text output
        text_content = self._extract_text_content(input_data)
        prohibited = self._check_prohibited_claims(text_content)
        if prohibited:
            violations.append(GuardrailViolation(
                guardrail_type="prohibited_claims",
                message=f"Prohibited claims detected: {', '.join(prohibited)}",
                current_value=prohibited,
                limit_value=self.config.prohibited_claims,
                enforcement="block",
            ))

        return GuardrailResult(
            allowed=len(violations) == 0,
            violations=violations,
            warnings=warnings,
        )

    async def check_post_execution(
        self,
        agent_config: Any,
        output_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> GuardrailResult:
        """Check guardrails after agent execution."""
        violations = []
        warnings = []

        # Check if output contains prohibited claims
        text_content = self._extract_text_content(output_data)
        prohibited = self._check_prohibited_claims(text_content)
        if prohibited:
            violations.append(GuardrailViolation(
                guardrail_type="prohibited_claims_output",
                message=f"Prohibited claims in output: {', '.join(prohibited)}",
                current_value=prohibited,
                limit_value=self.config.prohibited_claims,
                enforcement="block",
            ))

        # Check price in output if present
        if "price" in output_data:
            price = Decimal(str(output_data["price"]))
            product_id = output_data.get("product_id")
            if product_id:
                price_violations = await self._check_price_limits(
                    {"product_id": product_id, "price": price}, context
                )
                violations.extend(price_violations)

        return GuardrailResult(
            allowed=len(violations) == 0,
            violations=violations,
            warnings=warnings,
        )

    async def _check_price_limits(
        self,
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[GuardrailViolation]:
        """Check price guardrails."""
        violations = []
        product_id = params.get("product_id")
        new_price = params.get("price")

        if not product_id or new_price is None:
            return violations

        new_price = Decimal(str(new_price))

        # Get base price from context
        pricing = context.get("pricing", {})
        product_pricing = pricing.get(product_id, {})
        base_price = product_pricing.get("base_price")
        max_variation = Decimal(str(product_pricing.get("max_variation_pct", self.config.max_daily_price_change_pct)))
        min_price = product_pricing.get("min_price")
        max_price = product_pricing.get("max_price")

        if base_price:
            base_price = Decimal(str(base_price))
            variation = abs(new_price - base_price) / base_price * Decimal("100")
            if variation > max_variation:
                violations.append(GuardrailViolation(
                    guardrail_type="price_variation_exceeded",
                    message=f"Price variation {variation:.1f}% exceeds max {max_variation}%",
                    current_value=float(variation),
                    limit_value=float(max_variation),
                    enforcement="block",
                    metadata={"product_id": product_id, "base_price": float(base_price), "new_price": float(new_price)},
                ))

        if min_price and new_price < Decimal(str(min_price)):
            violations.append(GuardrailViolation(
                guardrail_type="price_below_minimum",
                message=f"Price {new_price} below minimum {min_price}",
                current_value=float(new_price),
                limit_value=float(min_price),
                enforcement="block",
            ))

        if max_price and new_price > Decimal(str(max_price)):
            violations.append(GuardrailViolation(
                guardrail_type="price_above_maximum",
                message=f"Price {new_price} above maximum {max_price}",
                current_value=float(new_price),
                limit_value=float(max_price),
                enforcement="block",
            ))

        return violations

    async def _check_budget_limits(
        self,
        agent_id: str,
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[GuardrailViolation]:
        """Check budget guardrails."""
        violations = []
        platform = params.get("platform")
        new_budget = params.get("daily_budget")

        if not platform or new_budget is None:
            return violations

        new_budget = Decimal(str(new_budget))

        # Get previous budget from context
        channels = context.get("channel_media_directives", [])
        prev_channel = next((c for c in channels if c.get("platform") == platform), None)

        if prev_channel:
            old_budget = Decimal(str(prev_channel.get("daily_budget", "0")))
            if old_budget > Decimal("0"):
                shift_pct = abs(new_budget - old_budget) / old_budget * Decimal("100")
                if shift_pct > self.config.max_daily_budget_shift_pct:
                    violations.append(GuardrailViolation(
                        guardrail_type="budget_shift_exceeded",
                        message=f"Budget shift {shift_pct:.1f}% exceeds max {self.config.max_daily_budget_shift_pct}%",
                        current_value=float(shift_pct),
                        limit_value=float(self.config.max_daily_budget_shift_pct),
                        enforcement="block",
                        metadata={"platform": platform, "old_budget": float(old_budget), "new_budget": float(new_budget)},
                    ))

        return violations

    async def _check_margin_limits(
        self,
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[GuardrailViolation]:
        """Check margin guardrails."""
        violations = []

        discount_pct = params.get("discount_pct")
        if discount_pct is not None:
            discount_pct = Decimal(str(discount_pct))
            if discount_pct > self.config.max_discount_pct:
                violations.append(GuardrailViolation(
                    guardrail_type="discount_exceeded",
                    message=f"Discount {discount_pct}% exceeds max {self.config.max_discount_pct}%",
                    current_value=float(discount_pct),
                    limit_value=float(self.config.max_discount_pct),
                    enforcement="block",
                ))

        return violations

    async def _check_variation_limits(
        self,
        agent_id: str,
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[GuardrailViolation]:
        """Check variation limits for scripts/creatives."""
        violations = []

        # This would compare new script/creative against previous version
        # For now, just log that variation check was requested
        logger.info("variation_check_requested", agent_id=agent_id, params=params)

        return violations

    async def _check_agent_creation_limits(
        self,
        params: Dict[str, Any]
    ) -> List[GuardrailViolation]:
        """Check agent creation limits."""
        violations = []

        # Check daily agent creation limit
        if self.pool:
            from datetime import date
            today = date.today()

            async with self.pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT COUNT(*) as count FROM agents
                        WHERE created_at::date = %s
                          AND parent_agent_id IS NOT NULL
                    """, (today,))
                    row = await cur.fetchone()
                    count = row["count"] if row else 0

            if count >= self.config.max_new_agents_per_day:
                violations.append(GuardrailViolation(
                    guardrail_type="agent_creation_limit",
                    message=f"Daily agent creation limit ({self.config.max_new_agents_per_day}) reached",
                    current_value=count,
                    limit_value=self.config.max_new_agents_per_day,
                    enforcement="block",
                ))

        return violations

    def _extract_text_content(self, data: Dict[str, Any]) -> str:
        """Extract all text content from a dictionary."""
        texts = []

        def extract(obj: Any) -> None:
            if isinstance(obj, str):
                texts.append(obj)
            elif isinstance(obj, dict):
                for v in obj.values():
                    extract(v)
            elif isinstance(obj, list):
                for item in obj:
                    extract(item)

        extract(data)
        return " ".join(texts).lower()

    def _check_prohibited_claims(self, text: str) -> List[str]:
        """Check for prohibited claims in text."""
        found = []
        for claim in self.config.prohibited_claims:
            if claim.lower() in text:
                found.append(claim)
        return found

    async def log_violation(
        self,
        agent_id: str,
        action: str,
        violations: List[GuardrailViolation],
        params: Dict[str, Any]
    ) -> None:
        """Log guardrail violation to database."""
        if not self.pool or not violations:
            return

        import json

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                for v in violations:
                    await cur.execute("""
                        INSERT INTO guardrail_violations (
                            agent_id, guardrail_type, current_value, limit_value,
                            action_taken, context, created_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (
                        agent_id,
                        v.guardrail_type,
                        v.current_value,
                        v.limit_value,
                        v.enforcement,
                        json.dumps({
                            "action": action,
                            "params": params,
                            "message": v.message,
                            "metadata": v.metadata,
                        }),
                        datetime.now(timezone.utc),
                    ))