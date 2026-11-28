# =========================================================================
# Guardrail Rules - Specific Rule Implementations
# =========================================================================

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .engine import GuardrailConfig, GuardrailViolation, GuardrailResult


class BaseGuardrailRule(ABC):
    """Base class for guardrail rules."""

    def __init__(self, config: GuardrailConfig):
        self.config = config

    @abstractmethod
    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
        """Check the rule against parameters and context."""
        pass


class PriceGuardrail(BaseGuardrailRule):
    """Price variation and limit guardrail."""

    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
        violations = []
        product_id = params.get("product_id")
        new_price = params.get("price")

        if not product_id or new_price is None:
            return violations

        new_price = Decimal(str(new_price))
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


class BudgetGuardrail(BaseGuardrailRule):
    """Daily budget shift guardrail."""

    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
        violations = []
        platform = params.get("platform")
        new_budget = params.get("daily_budget")

        if not platform or new_budget is None:
            return violations

        new_budget = Decimal(str(new_budget))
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
                    ))

        return violations


class MarginGuardrail(BaseGuardrailRule):
    """Margin and discount guardrail."""

    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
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

        # Check minimum margin if offer metrics provided
        offer_metrics = params.get("offer_metrics")
        if offer_metrics:
            for metric in offer_metrics:
                net_margin = metric.get("net_margin_pct")
                if net_margin is not None:
                    net_margin = Decimal(str(net_margin))
                    if net_margin < self.config.min_net_margin_pct:
                        violations.append(GuardrailViolation(
                            guardrail_type="margin_below_minimum",
                            message=f"Net margin {net_margin}% below minimum {self.config.min_net_margin_pct}%",
                            current_value=float(net_margin),
                            limit_value=float(self.config.min_net_margin_pct),
                            enforcement="block",
                        ))

        return violations


class VariationGuardrail(BaseGuardrailRule):
    """Content variation guardrail for scripts/creatives."""

    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
        violations = []

        # This would implement semantic similarity checks
        # For now, we just validate the structure
        new_script = params.get("script")
        new_creative = params.get("creative")

        if new_script:
            # Check script doesn't contain prohibited claims
            text = str(new_script).lower()
            for claim in self.config.prohibited_claims:
                if claim.lower() in text:
                    violations.append(GuardrailViolation(
                        guardrail_type="prohibited_claim_in_script",
                        message=f"Prohibited claim '{claim}' found in script",
                        current_value=claim,
                        limit_value="none",
                        enforcement="block",
                    ))

        if new_creative:
            text = str(new_creative).lower()
            for claim in self.config.prohibited_claims:
                if claim.lower() in text:
                    violations.append(GuardrailViolation(
                        guardrail_type="prohibited_claim_in_creative",
                        message=f"Prohibited claim '{claim}' found in creative",
                        current_value=claim,
                        limit_value="none",
                        enforcement="block",
                    ))

        return violations


class AgentCreationGuardrail(BaseGuardrailRule):
    """Agent creation rate limit guardrail."""

    def __init__(self, config: GuardrailConfig, pool=None):
        super().__init__(config)
        self.pool = pool

    async def check(self, params: Dict[str, Any], context: Dict[str, Any]) -> List[GuardrailViolation]:
        violations = []

        if not self.pool:
            return violations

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


class CompositeGuardrail:
    """Composite guardrail that runs multiple rules."""

    def __init__(self, config: GuardrailConfig, pool=None):
        self.rules = [
            PriceGuardrail(config),
            BudgetGuardrail(config),
            MarginGuardrail(config),
            VariationGuardrail(config),
            AgentCreationGuardrail(config, pool),
        ]

    async def check_all(self, params: Dict[str, Any], context: Dict[str, Any]) -> GuardrailResult:
        """Run all guardrail rules."""
        all_violations = []

        for rule in self.rules:
            violations = await rule.check(params, context)
            all_violations.extend(violations)

        return GuardrailResult(
            allowed=len(all_violations) == 0,
            violations=all_violations,
        )

    async def check_specific(
        self,
        rule_types: List[str],
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> GuardrailResult:
        """Run specific guardrail rules by type name."""
        rule_map = {
            "price": PriceGuardrail(self.config),
            "budget": BudgetGuardrail(self.config),
            "margin": MarginGuardrail(self.config),
            "variation": VariationGuardrail(self.config),
            "agent_creation": AgentCreationGuardrail(self.config, self.pool) if self.pool else None,
        }

        all_violations = []
        for rule_type in rule_types:
            rule = rule_map.get(rule_type)
            if rule:
                violations = await rule.check(params, context)
                all_violations.extend(violations)

        return GuardrailResult(
            allowed=len(all_violations) == 0,
            violations=all_violations,
        )