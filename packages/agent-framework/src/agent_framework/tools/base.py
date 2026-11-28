# =========================================================================
# Base Tool Classes
# =========================================================================

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


@dataclass
class ToolSpec:
    """Tool specification for LLM function calling."""
    name: str
    description: str
    parameters: Dict[str, Any]  # JSON Schema
    required: List[str] = field(default_factory=list)
    returns: Optional[Dict[str, Any]] = None


class ToolResult(BaseModel):
    """Result of tool execution."""
    model_config = ConfigDict(extra="allow")

    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Base class for all tools."""

    def __init__(self, name: str, description: str, **kwargs):
        self.name = name
        self.description = description
        self.config = kwargs

    @abstractmethod
    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        """Execute the tool with given arguments."""
        pass

    @abstractmethod
    def get_schema(self) -> Dict[str, Any]:
        """Get JSON schema for LLM function calling."""
        pass

    def get_spec(self) -> ToolSpec:
        """Get tool specification."""
        schema = self.get_schema()
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=schema.get("parameters", {}),
            required=schema.get("required", []),
            returns=schema.get("returns"),
        )


# =========================================================================
# Built-in Tools
# =========================================================================

class CreateCheckoutTool(BaseTool):
    """Create a checkout session for a product."""

    def __init__(self, payment_gateway_url: str, api_key: str):
        super().__init__(
            name="create_checkout",
            description="Create a checkout session for a product",
            payment_gateway_url=payment_gateway_url,
            api_key=api_key,
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        product_id = arguments.get("product_id")
        price = arguments.get("price")
        customer_email = arguments.get("customer_email")
        external_reference = arguments.get("external_reference")

        # In real implementation, call payment gateway API
        # For now, return mock response
        return ToolResult(
            success=True,
            data={
                "checkout_url": f"https://checkout.example.com/{product_id}",
                "session_id": f"sess_{product_id}_123",
                "expires_at": "2026-11-20T23:59:59Z",
            },
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "create_checkout",
                "description": "Create a checkout session for a product",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_id": {"type": "string", "description": "Product identifier"},
                        "price": {"type": "number", "description": "Price in BRL"},
                        "customer_email": {"type": "string", "description": "Customer email"},
                        "external_reference": {"type": "string", "description": "External reference for tracking"},
                    },
                    "required": ["product_id", "price"],
                },
            },
        }


class UpdateCRMTagsTool(BaseTool):
    """Update tags on a lead in CRM."""

    def __init__(self, crm_api_url: str, api_key: str):
        super().__init__(
            name="update_crm_tags",
            description="Update tags on a lead in CRM",
            crm_api_url=crm_api_url,
            api_key=api_key,
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        lead_id = arguments.get("lead_id")
        tags = arguments.get("tags", [])
        add = arguments.get("add", True)

        # In real implementation, call CRM API
        return ToolResult(
            success=True,
            data={"lead_id": lead_id, "tags_updated": tags, "action": "add" if add else "remove"},
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "update_crm_tags",
                "description": "Update tags on a lead in CRM",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string", "description": "Lead identifier"},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "Tags to add/remove"},
                        "add": {"type": "boolean", "description": "Whether to add (true) or remove (false) tags", "default": True},
                    },
                    "required": ["lead_id", "tags"],
                },
            },
        }


class ScheduleFollowupTool(BaseTool):
    """Schedule a follow-up message/task."""

    def __init__(self, scheduler_url: str):
        super().__init__(
            name="schedule_followup",
            description="Schedule a follow-up message or task",
            scheduler_url=scheduler_url,
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        lead_id = arguments.get("lead_id")
        channel = arguments.get("channel")
        message = arguments.get("message")
        schedule_at = arguments.get("schedule_at")  # ISO datetime

        # In real implementation, schedule via queue/scheduler
        return ToolResult(
            success=True,
            data={
                "task_id": f"followup_{lead_id}_{channel}",
                "scheduled_at": schedule_at,
            },
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "schedule_followup",
                "description": "Schedule a follow-up message or task",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string", "description": "Lead identifier"},
                        "channel": {"type": "string", "description": "Channel (whatsapp, email, etc)"},
                        "message": {"type": "string", "description": "Follow-up message"},
                        "schedule_at": {"type": "string", "format": "date-time", "description": "When to send"},
                    },
                    "required": ["lead_id", "channel", "message", "schedule_at"],
                },
            },
        }


class SendProofTool(BaseTool):
    """Send social proof (testimonial, case study) to lead."""

    def __init__(self, content_store_url: str):
        super().__init__(
            name="send_proof",
            description="Send social proof to lead",
            content_store_url=content_store_url,
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        lead_id = arguments.get("lead_id")
        proof_type = arguments.get("proof_type")  # testimonial, case_study, metric
        proof_id = arguments.get("proof_id")

        # In real implementation, fetch and send proof
        return ToolResult(
            success=True,
            data={"proof_type": proof_type, "proof_id": proof_id, "sent_to": lead_id},
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "send_proof",
                "description": "Send social proof to lead",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string", "description": "Lead identifier"},
                        "proof_type": {"type": "string", "enum": ["testimonial", "case_study", "metric"]},
                        "proof_id": {"type": "string", "description": "Specific proof identifier"},
                    },
                    "required": ["lead_id", "proof_type"],
                },
            },
        }


class CalculateROITool(BaseTool):
    """Calculate ROI for a lead/offer combination."""

    def __init__(self):
        super().__init__(
            name="calculate_roi",
            description="Calculate ROI for a lead/offer combination",
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        lead_score = arguments.get("lead_score", 50)
        offer_margin = arguments.get("offer_margin", 0)
        estimated_cac = arguments.get("estimated_cac", 0)
        projected_ltv = arguments.get("projected_ltv", 0)

        # Simple ROI calculation
        if estimated_cac > 0:
            roi = ((offer_margin + projected_ltv) - estimated_cac) / estimated_cac * 100
        else:
            roi = 0

        return ToolResult(
            success=True,
            data={
                "roi_pct": round(roi, 2),
                "lead_score": lead_score,
                "offer_margin": offer_margin,
                "estimated_cac": estimated_cac,
                "projected_ltv": projected_ltv,
            },
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "calculate_roi",
                "description": "Calculate ROI for a lead/offer combination",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lead_score": {"type": "integer", "description": "Lead score 0-100", "default": 50},
                        "offer_margin": {"type": "number", "description": "Offer margin in BRL", "default": 0},
                        "estimated_cac": {"type": "number", "description": "Estimated CAC in BRL", "default": 0},
                        "projected_ltv": {"type": "number", "description": "Projected LTV in BRL", "default": 0},
                    },
                },
            },
        }


class CheckAvailabilityTool(BaseTool):
    """Check product/capacity availability."""

    def __init__(self, inventory_url: str):
        super().__init__(
            name="check_availability",
            description="Check product or capacity availability",
            inventory_url=inventory_url,
        )

    async def execute(self, arguments: Dict[str, Any]) -> ToolResult:
        product_id = arguments.get("product_id")
        quantity = arguments.get("quantity", 1)

        # In real implementation, check inventory
        return ToolResult(
            success=True,
            data={"product_id": product_id, "available": True, "quantity": quantity},
        )

    def get_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "check_availability",
                "description": "Check product or capacity availability",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_id": {"type": "string", "description": "Product identifier"},
                        "quantity": {"type": "integer", "description": "Quantity needed", "default": 1},
                    },
                    "required": ["product_id"],
                },
            },
        }


# Tool factory for easy registration
def create_default_tools(config: Dict[str, Any]) -> Dict[str, BaseTool]:
    """Create default tool set from configuration."""
    return {
        "create_checkout": CreateCheckoutTool(
            payment_gateway_url=config.get("PAYMENT_GATEWAY_URL", ""),
            api_key=config.get("PAYMENT_API_KEY", ""),
        ),
        "update_crm_tags": UpdateCRMTagsTool(
            crm_api_url=config.get("CRM_API_URL", ""),
            api_key=config.get("CRM_API_KEY", ""),
        ),
        "schedule_followup": ScheduleFollowupTool(
            scheduler_url=config.get("SCHEDULER_URL", ""),
        ),
        "send_proof": SendProofTool(
            content_store_url=config.get("CONTENT_STORE_URL", ""),
        ),
        "calculate_roi": CalculateROITool(),
        "check_availability": CheckAvailabilityTool(
            inventory_url=config.get("INVENTORY_URL", ""),
        ),
    }