"""Agent Architect Sandbox - Meta-agente para criar, testar e versionar agentes especialistas"""

from .models import (
    AgentStatus, AgentSpec, TestCase, SandboxResult, EvaluationResult
)
from .architect_agent import (
    ArchitectAgent, InMemoryAgentRegistry, InMemoryContextStore, create_architect
)
from .sandbox import AgentSandbox
from .evaluator import SandboxEvaluator
from .templates import (
    get_template, list_templates, render_prompt,
    get_template_guardrails, get_template_tools, get_template_test_cases,
    validate_template_variables
)
from .prompt_loader import (
    load_prompt, render_system_prompt, get_default_guardrails,
    get_base_tools, get_required_test_cases, list_available_prompts,
    validate_variables
)

__all__ = [
    # Models
    "AgentStatus", "AgentSpec", "TestCase", "SandboxResult", "EvaluationResult",
    # Architect
    "ArchitectAgent", "InMemoryAgentRegistry", "InMemoryContextStore", "create_architect",
    # Sandbox & Evaluator
    "AgentSandbox", "SandboxEvaluator",
    # Templates (new YAML-based)
    "get_template", "list_templates", "render_prompt",
    "get_template_guardrails", "get_template_tools", "get_template_test_cases",
    "validate_template_variables",
    # Prompt Loader
    "load_prompt", "render_system_prompt", "get_default_guardrails",
    "get_base_tools", "get_required_test_cases", "list_available_prompts",
    "validate_variables",
]

__version__ = "1.0.0"