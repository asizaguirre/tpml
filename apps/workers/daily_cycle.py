#!/usr/bin/env python3
# =========================================================================
# Daily Cycle Worker - Executes the autonomous daily cycle (05:30-06:30 BRT)
# =========================================================================

"""
Daily Cycle Worker orchestrates the 5-agent pipeline:
1. Scout - Signal collection
2. Validator - Opportunity validation
3. Architect - New agent proposals
4. Maestro - Context versioning & publishing
5. Creative - Asset generation

Runs at 05:30 BRT via n8n schedule trigger, but can also be invoked manually.
"""

import os
import sys
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

import httpx
from pydantic import BaseModel, Field

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("daily_cycle")

# Config
FASTAPI_BASE_URL = os.environ.get("FASTAPI_BASE_URL", "http://api:8000")
LLM_CHAT_ENDPOINT = os.environ.get("LLM_CHAT_ENDPOINT", f"{FASTAPI_BASE_URL}/internal/llm/chat")
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "claude-3-5-sonnet-20241022")


# =========================================================================
# Data Models
# =========================================================================

class ScoutReport(BaseModel):
    signals_collected: List[Dict[str, Any]] = []
    opportunities: List[Dict[str, Any]] = []
    new_niches: List[Dict[str, Any]] = []
    declining_products: List[Dict[str, Any]] = []
    context_version: str


class ValidatedOpportunity(BaseModel):
    validated_opportunities: List[Dict[str, Any]] = []
    context_version: str


class ArchitectProposals(BaseModel):
    new_agents: List[Dict[str, Any]] = []
    context_version: str


class MaestroOutput(BaseModel):
    new_context_version: str
    context_payload: Dict[str, Any]


class CreativeAssets(BaseModel):
    generated_assets: List[Dict[str, Any]] = []


# =========================================================================
# Agent Invocations
# =========================================================================

async def call_scout(context_version: str, date_str: str) -> ScoutReport:
    """Call Scout agent to collect signals."""
    logger.info(f"Calling Scout agent for context {context_version}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/agents/scout/run",
            json={"context_version": context_version, "date": date_str}
        )
        response.raise_for_status()
        return ScoutReport(**response.json())


async def call_validator(scout_report: ScoutReport, context_version: str) -> ValidatedOpportunity:
    """Call Validator agent to validate opportunities."""
    logger.info(f"Calling Validator agent for context {context_version}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/agents/validator/run",
            json={"scout_report": scout_report.model_dump(), "context_version": context_version}
        )
        response.raise_for_status()
        return ValidatedOpportunity(**response.json())


async def call_architect(validated_opportunities: List[Dict[str, Any]], context_version: str) -> ArchitectProposals:
    """Call Architect agent to propose new agents."""
    logger.info(f"Calling Architect agent for context {context_version}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/agents/architect/run",
            json={"validated_opportunities": validated_opportunities, "context_version": context_version}
        )
        response.raise_for_status()
        return ArchitectProposals(**response.json())


async def call_maestro(
    validated_opportunities: List[Dict[str, Any]],
    new_agents: List[Dict[str, Any]],
    context_version: str,
    date_str: str
) -> MaestroOutput:
    """Call Maestro agent to create new context version."""
    logger.info(f"Calling Maestro agent for context {context_version}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/agents/maestro/run",
            json={
                "validated_opportunities": validated_opportunities,
                "new_agents": new_agents,
                "context_version": context_version,
                "date": date_str
            }
        )
        response.raise_for_status()
        return MaestroOutput(**response.json())


async def call_creative(context_version: str, active_offers: List[Dict[str, Any]]) -> CreativeAssets:
    """Call Creative agent to generate assets."""
    logger.info(f"Calling Creative agent for context {context_version}")

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/agents/creative/run",
            json={"context_version": context_version, "active_offers": active_offers}
        )
        response.raise_for_status()
        return CreativeAssets(**response.json())


async def publish_context(
    context_version: str,
    previous_version: str,
    valid_for_date: str,
    context_payload: Dict[str, Any],
    snapshot_ads_state: Dict[str, Any]
) -> Dict[str, Any]:
    """Publish new context version."""
    logger.info(f"Publishing context {context_version} (previous: {previous_version})")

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
    """Get current ads state snapshot."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{FASTAPI_BASE_URL}/internal/ads/snapshot",
            json={"context_version": context_version}
        )
        response.raise_for_status()
        return response.json()


async def send_daily_alert(message: str):
    """Send daily cycle completion alert."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            await client.post(
                f"{FASTAPI_BASE_URL}/v1/alerts/daily-cycle",
                json={"message": message, "timestamp": datetime.now(timezone.utc).isoformat()}
            )
        except Exception as e:
            logger.warning(f"Failed to send daily alert: {e}")


# =========================================================================
# Main Daily Cycle
# =========================================================================

async def run_daily_cycle():
    """Execute the complete daily autonomous cycle."""
    # Determine date (yesterday's data for today's context)
    now_brt = datetime.now(timezone.utc) - timedelta(hours=3)  # BRT = UTC-3
    date_str = now_brt.date().isoformat()
    valid_for_date = date_str

    logger.info(f"Starting daily cycle for {date_str}")

    # Get active context
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{FASTAPI_BASE_URL}/v1/context/active")
        response.raise_for_status()
        active_ctx = response.json()

    context_version = active_ctx.get("context_version", "unknown")
    logger.info(f"Active context: {context_version}")

    try:
        # Step 1: Scout - Signal Collection
        logger.info("Step 1/5: Scout - Collecting signals...")
        scout_report = await call_scout(context_version, date_str)
        logger.info(f"Scout found {len(scout_report.opportunities)} opportunities")

        # Step 2: Validator - Validate Opportunities
        logger.info("Step 2/5: Validator - Validating opportunities...")
        validated = await call_validator(scout_report, context_version)
        logger.info(f"Validator approved {len(validated.validated_opportunities)} opportunities")

        # Step 3: Architect - Propose New Agents
        logger.info("Step 3/5: Architect - Proposing new agents...")
        architect = await call_architect(validated.validated_opportunities, context_version)
        logger.info(f"Architect proposed {len(architect.new_agents)} new agents")

        # Step 4: Maestro - Create New Context Version
        logger.info("Step 4/5: Maestro - Creating new context version...")
        ads_snapshot = await get_ads_snapshot(context_version)
        maestro = await call_maestro(
            validated.validated_opportunities,
            architect.new_agents,
            context_version,
            date_str
        )
        logger.info(f"Maestro created new version: {maestro.new_context_version}")

        # Step 5: Creative - Generate Assets
        logger.info("Step 5/5: Creative - Generating assets...")
        creative = await call_creative(maestro.new_context_version, maestro.context_payload.get("active_offers", []))
        logger.info(f"Creative generated {len(creative.generated_assets)} assets")

        # Publish new context
        await publish_context(
            context_version=maestro.new_context_version,
            previous_version=context_version,
            valid_for_date=valid_for_date,
            context_payload=maestro.context_payload,
            snapshot_ads_state=ads_snapshot
        )

        # Send completion alert
        await send_daily_alert(
            f"Daily cycle completed for {date_str}. "
            f"New context: {maestro.new_context_version}. "
            f"Opportunities: {len(validated.validated_opportunities)}. "
            f"New agents: {len(architect.new_agents)}."
        )

        logger.info(f"Daily cycle completed successfully. New context: {maestro.new_context_version}")
        return {
            "success": True,
            "date": date_str,
            "previous_version": context_version,
            "new_version": maestro.new_context_version,
            "opportunities_validated": len(validated.validated_opportunities),
            "new_agents_proposed": len(architect.new_agents),
            "assets_generated": len(creative.generated_assets),
        }

    except Exception as e:
        logger.error(f"Daily cycle failed: {e}", exc_info=True)
        await send_daily_alert(f"Daily cycle FAILED for {date_str}: {str(e)}")
        return {"success": False, "error": str(e), "date": date_str}


def main():
    """Entry point."""
    try:
        result = asyncio.run(run_daily_cycle())
        if result.get("success"):
            sys.exit(0)
        else:
            sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Daily cycle interrupted")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()