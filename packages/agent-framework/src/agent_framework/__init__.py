# =========================================================================
# Agent Framework - LangGraph-based Agent Framework
# =========================================================================

"""
Agent Framework for Growth & Revenue Context Engine.

Provides:
- LangGraph-based agent orchestration
- Context versioning with atomic publish/rollback
- Guardrails engine with hard limits
- Sandbox testing for agent validation
- Tool registration and execution
"""

__version__ = "1.0.0"

# Core exports
from .core.base import BaseAgent, AgentConfig, AgentState
from .core.registry import AgentRegistry, AgentSpec
from .core.executor import AgentExecutor, ExecutionContext

# Context versioning
from .context.store import ContextStore, ContextVersion
from .context.versioning import VersionManager, AtomicPublisher

# Guardrails
from .guardrails.engine import GuardrailsEngine, GuardrailConfig, GuardrailViolation
from .guardrails.rules import PriceGuardrail, BudgetGuardrail, MarginGuardrail, VariationGuardrail

# Sandbox
from .sandbox.runner import SandboxRunner, SandboxResult, TestCase
from .sandbox.validator import SandboxValidator

# Tools
from .tools.registry import ToolRegistry, ToolSpec
from .tools.base import BaseTool, ToolResult

# LLM
from .llm.gateway import LLMGateway, LLMConfig, LLMResponse

__all__ = [
    # Core
    "BaseAgent",
    "AgentConfig",
    "AgentState",
    "AgentRegistry",
    "AgentSpec",
    "AgentExecutor",
    "ExecutionContext",
    # Context
    "ContextStore",
    "ContextVersion",
    "VersionManager",
    "AtomicPublisher",
    # Guardrails
    "GuardrailsEngine",
    "GuardrailConfig",
    "GuardrailViolation",
    "PriceGuardrail",
    "BudgetGuardrail",
    "MarginGuardrail",
    "VariationGuardrail",
    # Sandbox
    "SandboxRunner",
    "SandboxResult",
    "TestCase",
    "SandboxValidator",
    # Tools
    "ToolRegistry",
    "ToolSpec",
    "BaseTool",
    "ToolResult",
    # LLM
    "LLMGateway",
    "LLMConfig",
    "LLMResponse",
]