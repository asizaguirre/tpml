"""Agent Architect Sandbox - Agent Templates (loaded from YAML prompts)"""

from typing import Dict, Any, List, Optional
from .prompt_loader import (
    load_prompt,
    render_system_prompt,
    get_default_guardrails,
    get_base_tools,
    get_required_test_cases,
    list_available_prompts,
    validate_variables,
)


def _build_template_from_yaml(agent_type: str) -> Dict[str, Any]:
    """Constrói template compatível a partir do YAML."""
    prompt_data = load_prompt(agent_type)

    return {
        "type": prompt_data["agent_type"],
        "name": prompt_data["name"],
        "description": prompt_data["description"],
        "base_tools": prompt_data["base_tools"],
        "default_guardrails": prompt_data["default_guardrails"],
        "base_prompt": prompt_data["system_prompt_template"],
        "required_test_cases": [
            tc["name"] if isinstance(tc, dict) else tc
            for tc in prompt_data["required_test_cases"]
        ],
        "required_variables": prompt_data.get("required_variables", []),
    }


# Carregar todos os templates dos YAMLs
AGENT_TEMPLATES: Dict[str, Dict[str, Any]] = {}
for agent_type in [
    "sales_specialist",
    "media_buyer",
    "creative_writer",
    "support_agent",
    "niche_researcher",
    "organic_revenue_agent",
    "maestro",
]:
    try:
        AGENT_TEMPLATES[agent_type] = _build_template_from_yaml(agent_type)
    except Exception as e:
        # Fallback para templates hardcoded se YAML falhar
        pass


def get_template(template_id: str) -> Dict[str, Any]:
    """Get agent template by ID"""
    return AGENT_TEMPLATES.get(template_id, AGENT_TEMPLATES.get("sales_specialist", {}))


def list_templates() -> List[Dict[str, str]]:
    """List available templates"""
    return [
        {"id": k, "name": v["name"], "description": v["description"], "type": v["type"]}
        for k, v in AGENT_TEMPLATES.items()
    ]


def render_prompt(template_id: str, variables: Dict[str, Any]) -> str:
    """
    Renderiza o system prompt do template com as variáveis fornecidas.
    Usa o template YAML completo.
    """
    return render_system_prompt(template_id, variables)


def get_template_guardrails(template_id: str) -> Dict[str, Any]:
    """Retorna guardrails padrão do template"""
    return get_default_guardrails(template_id)


def get_template_tools(template_id: str) -> List[str]:
    """Retorna tools base do template"""
    return get_base_tools(template_id)


def get_template_test_cases(template_id: str) -> List[Dict[str, Any]]:
    """Retorna test cases obrigatórios do template"""
    return get_required_test_cases(template_id)


def validate_template_variables(template_id: str, variables: Dict[str, Any]) -> tuple[bool, List[str]]:
    """Valida se todas as variáveis obrigatórias estão presentes"""
    return validate_variables(template_id, variables)