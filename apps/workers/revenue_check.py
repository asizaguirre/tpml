#!/usr/bin/env python3
# =========================================================================
# Revenue Check Worker - Margin validation and guardrails enforcement
# =========================================================================

"""
Revenue Check Worker runs every 4 hours to:
1. Get active context and guardrails
2. Query revenue metrics for active offers
3. Validate margins against guardrails
4. Pause violating offers
5. Revalidate and publish updated context if needed
"""

import os
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Any, List

import httpx
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("revenue_check")

FASTAPI_BASE_URL = os.environ.get("FASTAPI_BASE_URL", "http://api:8000")


class RevenueMetrics(BaseModel):
    offers: List[Dict[str, Any]] = []


class GuardrailsConfig(BaseModel):
    min_net_margin_pct: Decimal = Decimal("25.00")
    max_cac_payback_days: int = 30
    max_daily_price_change_pct: Decimal = Decimal("15.00")
    max_daily_budget_shift_pct: Decimal = Decimal("25.00")
    max_new_agents_per_day: int = 2


async def get_active_context() -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{FASTAPI_BASE_URL}/v1/context/active")
        response.raise_for_status()
        return response.json()


async def get_revenue_metrics(context_version: str, hours: int = 4) -> RevenueMetrics:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/revenue/metrics",
            json={"context_version": context_version, "hours": hours}
        )
        response.raise_for_status()
        return RevenueMetrics(**response.json())


async def pause_offers(offer_ids: List[str], reason: str, context_version: str) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/offers/pause",
            json={"offer_ids": offer_ids, "reason": reason, "context_version": context_version}
        )
        response.raise_for_status()
        return response.json()


async def revalidate_context(
    draft_context: Dict[str, Any],
    offer_metrics: List[Dict[str, Any]],
    guardrails: Dict[str, Any]
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/v1/context/validate-and-build",
            json={
                "draft_context": draft_context,
                "offer_metrics": offer_metrics,
                "guardrails": guardrails
            }
        )
        response.raise_for_status()
        return response.json()


async def publish_context(
    context_version: str,
    previous_version: str,
    valid_for_date: str,
    context_payload: Dict[str, Any],
    snapshot_ads_state: Dict[str, Any]
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/v1/context/publish",
            json={
                "context_version": context_version,
                "previous_version": previous_version,
                "valid_for_date": valid_for_date,
                "context_payload": context_payload,
                "snapshot_ads_state": snapshot_ads_state
            }
        )
        response.raise_for_status()
        return response.json()


async def get_ads_snapshot(context_version: str) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/ads/snapshot",
            json={"context_version": context_version}
        )
        response.raise_for_status()
        return response.json()


async def send_alert(violations: List[Dict], warnings: List[Dict], actions: List[str]):
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            await client.post(
                f"{FASTAPI_BASE_URL}/v1/alerts/revenue",
                json={
                    "type": "REVENUE_CHECK",
                    "violations": violations,
                    "warnings": warnings,
                    "actions_taken": actions,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
        except Exception as e:
            logger.warning(f"Failed to send revenue alert: {e}")


async def run_revenue_check():
    """Run revenue check cycle."""
    logger.info("Starting revenue check cycle...")

    # Get active context
    context = await get_active_context()
    context_version = context.get("context_version", "unknown")
    payload = context.get("context_payload", {})
    guardrails_data = payload.get("guardrails", {})

    guardrails = GuardrailsConfig(
        min_net_margin_pct=Decimal(str(guardrails_data.get("min_net_margin_pct", 25))),
        max_cac_payback_days=guardrails_data.get("max_cac_payback_days", 30),
    )

    logger.info(f"Guardrails: min_margin={guardrails.min_net_margin_pct}%, max_cac_payback={guardrails.max_cac_payback_days}d")

    # Get revenue metrics
    metrics = await get_revenue_metrics(context_version, hours=4)
    offers = metrics.offers

    logger.info(f"Checking {len(offers)} offers...")

    violations = []
    warnings = []
    actions_taken = []

    for offer in offers:
        offer_id = offer.get("offer_id")
        net_margin = offer.get("net_margin_pct", 0)
        net_revenue = offer.get("net_revenue", 0)
        gross_revenue = offer.get("gross_revenue", 0)
        cac_payback = offer.get("cac_payback_days")

        # Check margin guardrail
        if net_margin < float(guardrails.min_net_margin_pct):
            violations.append({
                "type": "MARGIN_BELOW_GUARDRAIL",
                "offer_id": offer_id,
                "current_margin": net_margin,
                "required_margin": float(guardrails.min_net_margin_pct),
                "net_revenue": net_revenue,
                "gross_revenue": gross_revenue,
                "action": "PAUSE_OFFER",
                "message": f"Oferta {offer_id} com margem {net_margin}% abaixo do mínimo {guardrails.min_net_margin_pct}%"
            })
        elif net_margin < float(guardrails.min_net_margin_pct) * 1.2:
            warnings.append({
                "type": "MARGIN_WARNING",
                "offer_id": offer_id,
                "current_margin": net_margin,
                "required_margin": float(guardrails.min_net_margin_pct),
                "message": f"Oferta {offer_id} com margem {net_margin}% próxima do limite ({guardrails.min_net_margin_pct}%)"
            })

        # Check CAC payback
        if cac_payback and cac_payback > guardrails.max_cac_payback_days:
            warnings.append({
                "type": "CAC_PAYBACK_WARNING",
                "offer_id": offer_id,
                "cac_payback_days": cac_payback,
                "max_allowed": guardrails.max_cac_payback_days,
                "message": f"Oferta {offer_id} CAC payback {cac_payback} dias excede máximo {guardrails.max_cac_payback_days}"
            })

    # Handle violations
    if violations:
        violating_offer_ids = [v["offer_id"] for v in violations]
        logger.warning(f"Violations found for offers: {violating_offer_ids}")

        # Pause violating offers
        await pause_offers(violating_offer_ids, "MARGIN_BELOW_GUARDRAIL", context_version)
        actions_taken.extend([f"PAUSED: {v['offer_id']} ({v['message']})" for v in violations])

        # Revalidate context
        revalidation = await revalidate_context(payload, offers, guardrails_data)

        if revalidation.get("approved"):
            # Publish updated context
            new_version = revalidation["validated_context"]["new_version"]
            ads_snapshot = await get_ads_snapshot(context_version)

            await publish_context(
                context_version=new_version,
                previous_version=context_version,
                valid_for_date=datetime.now(timezone.utc).date().isoformat(),
                context_payload=revalidation["validated_context"],
                snapshot_ads_state=ads_snapshot
            )
            actions_taken.append(f"Published new context version: {new_version}")
        else:
            actions_taken.append("Context revalidation failed - manual intervention required")

    # Send alert
    await send_alert(violations, warnings, actions_taken)

    logger.info(f"Revenue check completed. Violations: {len(violations)}, Warnings: {len(warnings)}")

    return {
        "context_version": context_version,
        "offers_checked": len(offers),
        "violations": violations,
        "warnings": warnings,
        "actions_taken": actions_taken,
    }


def main():
    try:
        result = asyncio.run(run_revenue_check())
        print(f"Revenue check result: {result}")
    except Exception as e:
        logger.error(f"Revenue check failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()