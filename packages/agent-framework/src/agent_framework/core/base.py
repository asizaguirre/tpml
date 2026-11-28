# =========================================================================
# Base Agent Classes
# =========================================================================

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TypeVar, Generic
from enum import Enum

from pydantic import BaseModel, Field, ConfigDict


class AgentType(str, Enum):
    """Types of agents in the system."""
    SCOUT = "scout"
    VALIDATOR = "validator"
    ARCHITECT = "architect"
    MAESTRO = "maestro"
    SALES = "sales"
    MEDIA = "media"
    CREATIVE = "creative"
    SUPPORT = "support"
    CLOSER = "closer"
    SETTER = "setter"


class ExecutionType(str, Enum):
    """Types of agent execution."""
    DAILY = "daily"
    REACTIVE = "reactive"
    SCHEDULED = "scheduled"
    MANUAL = "manual"


@dataclass
class AgentConfig:
    """Configuration for an agent."""
    id: str
    name: str
    type: AgentType
    version: str
    system_prompt: str
    tools: List[str] = field(default_factory=list)
    guardrails: Dict[str, Any] = field(default_factory=dict)
    knowledge_base: Optional[Dict[str, Any]] = None
    test_cases: List[Dict[str, Any]] = field(default_factory=list)
    model: str = "claude-3-5-sonnet-20241022"
    temperature: float = 0.7
    max_tokens: int = 2000
    timeout_seconds: int = 30
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentState:
    """Runtime state of an agent during execution."""
    agent_id: str
    execution_id: str
    context_version: str
    input_data: Dict[str, Any]
    output_data: Dict[str, Any] = field(default_factory=dict)
    tools_called: List[Dict[str, Any]] = field(default_factory=list)
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    success: bool = False
    error_message: Optional[str] = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None


class BaseAgent(ABC):
    """Base class for all agents."""

    def __init__(self, config: AgentConfig):
        self.config = config
        self.agent_id = config.id
        self.name = config.name
        self.type = config.type
        self.version = config.version

    @abstractmethod
    async def execute(self, state: AgentState) -> AgentState:
        """Execute the agent with given state."""
        pass

    @abstractmethod
    async def validate_input(self, input_data: Dict[str, Any]) -> bool:
        """Validate input before execution."""
        pass

    def get_system_prompt(self, context: Dict[str, Any]) -> str:
        """Get system prompt with context interpolation."""
        prompt = self.config.system_prompt
        for key, value in context.items():
            placeholder = f"{{{{{key}}}}}"
            if placeholder in prompt:
                prompt = prompt.replace(placeholder, str(value))
        return prompt

    def create_execution_state(
        self,
        context_version: str,
        input_data: Dict[str, Any]
    ) -> AgentState:
        """Create a new execution state."""
        return AgentState(
            agent_id=self.agent_id,
            execution_id=str(uuid.uuid4()),
            context_version=context_version,
            input_data=input_data,
        )


class AgentSpec(BaseModel):
    """Specification for agent registration."""
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    type: AgentType
    version: str
    system_prompt: str
    tools: List[str] = Field(default_factory=list)
    guardrails: Dict[str, Any] = Field(default_factory=dict)
    knowledge_base: Optional[Dict[str, Any]] = None
    test_cases: List[Dict[str, Any]] = Field(default_factory=list)
    status: str = "active"
    parent_agent_id: Optional[str] = None
    created_by: Optional[str] = None

    def to_config(self) -> AgentConfig:
        return AgentConfig(
            id=self.id,
            name=self.name,
            type=self.type,
            version=self.version,
            system_prompt=self.system_prompt,
            tools=self.tools,
            guardrails=self.guardrails,
            knowledge_base=self.knowledge_base,
            test_cases=self.test_cases,
        )