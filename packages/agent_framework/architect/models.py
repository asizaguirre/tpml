"""Agent Architect Sandbox - Models (Pydantic v2)"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class AgentStatus(str, Enum):
    SANDBOX = "sandbox"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    REJECTED = "rejected"


class TestCase(BaseModel):
    name: str
    input: str
    expected: Dict[str, Any] = Field(default_factory=dict)
    description: Optional[str] = None


class AgentSpec(BaseModel):
    id: str
    name: str
    type: str
    version: str = "1.0.0"
    system_prompt: str
    tools: List[str] = Field(default_factory=list)
    guardrails: Dict[str, Any] = Field(default_factory=dict)
    knowledge_base: List[str] = Field(default_factory=list)
    test_cases: List[TestCase] = Field(default_factory=list)
    status: AgentStatus = AgentStatus.SANDBOX
    parent_agent_id: Optional[str] = None
    sandbox_score: Optional[float] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: str = "architect_agent"
    niche_context: Dict[str, Any] = Field(default_factory=dict)


class SandboxResult(BaseModel):
    run_id: str
    agent_id: str
    timestamp: datetime
    results: List[Dict[str, Any]]
    summary: Dict[str, int]


class EvaluationResult(BaseModel):
    passed: bool
    score: float = Field(ge=0, le=1)
    failures: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    recommendation: str  # approve | reject | needs_fix