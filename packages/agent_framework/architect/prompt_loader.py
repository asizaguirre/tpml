"""Agent Architect - Prompt Loader for YAML System Prompts"""

import yaml
from pathlib import Path
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"

# Cache de prompts carregados
_prompt_cache: Dict[str, Dict[str, Any]] = {}

# Mapeamento de tipo de agente para arquivo YAML
PROMPT_FILES = {
    "sales_specialist": "closer_organico.yaml",
    "media_buyer": "media_buyer.yaml",
    "creative_writer": "creative_writer.yaml",
    "support_agent": "support_agent.yaml",
    "niche_researcher": "niche_researcher.yaml",
    "organic_revenue_agent": "organic_revenue.yaml",
    "maestro": "maestro.yaml",
}


def load_prompt(agent_type: str) -> Dict[str, Any]:
    """
    Carrega o prompt YAML para um tipo de agente.
    Usa cache para evitar leituras repetidas.
    """
    if agent_type in _prompt_cache:
        return _prompt_cache[agent_type]

    filename = PROMPT_FILES.get(agent_type)
    if not filename:
        raise ValueError(f"Unknown agent type: {agent_type}")

    filepath = PROMPTS_DIR / filename
    if not filepath.exists():
        raise FileNotFoundError(f"Prompt file not found: {filepath}")

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        # Validar estrutura mínima
        required_keys = [
            "agent_type",
            "name",
            "description",
            "system_prompt_template",
            "required_variables",
            "default_guardrails",
            "base_tools",
            "required_test_cases",
        ]
        for key in required_keys:
            if key not in data:
                logger.warning(f"Prompt {agent_type} missing key: {key}")

        _prompt_cache[agent_type] = data
        return data

    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in {filepath}: {e}")


def render_system_prompt(agent_type: str, variables: Dict[str, Any]) -> str:
    """
    Renderiza o system_prompt_template com as variáveis fornecidas.
    Suporta variáveis aninhadas (ex: offer.pricing.price).
    Converte templates Jinja2-style {{var}} para Python-style {var}.
    Substitui pontos por underscores nas variáveis para compatibilidade com .format().
    """
    prompt_data = load_prompt(agent_type)
    template = prompt_data["system_prompt_template"]

    # Convert Jinja2-style {{var}} to Python-style {var}
    import re
    template = re.sub(r'\{\{(\w+(?:\.\w+)*)\}\}', r'{\1}', template)

    # Also convert any remaining {{var}} patterns
    template = re.sub(r'\{\{([^}]+)\}\}', r'{\1}', template)

    # Flatten nested variables for template rendering
    flat_vars = _flatten_dict(variables)

    # Convert dots to underscores in both template and variables for .format() compatibility
    safe_template = re.sub(r'\{(\w+(?:\.\w+)*)\}', lambda m: '{' + m.group(1).replace('.', '_') + '}', template)
    safe_vars = {k.replace('.', '_'): v for k, v in flat_vars.items()}

    # Render template
    try:
        return safe_template.format(**safe_vars)
    except KeyError as e:
        missing = str(e).strip("'")
        logger.warning(f"Missing variable in template for {agent_type}: {missing}")
        # Return template with missing var marked
        return safe_template.replace(f"{{{missing}}}", f"[MISSING: {missing}]")


def _flatten_dict(d: Dict[str, Any], parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
    """Aplana dicionário aninhado para uso em templates."""
    items = {}
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.update(_flatten_dict(v, new_key, sep=sep))
        elif isinstance(v, list):
            items[new_key] = ", ".join(str(x) for x in v)
        else:
            items[new_key] = v
    return items


def get_default_guardrails(agent_type: str) -> Dict[str, Any]:
    """Retorna os guardrails padrão para um tipo de agente."""
    prompt_data = load_prompt(agent_type)
    return prompt_data.get("default_guardrails", {})


def get_base_tools(agent_type: str) -> list:
    """Retorna as tools base para um tipo de agente."""
    prompt_data = load_prompt(agent_type)
    return prompt_data.get("base_tools", [])


def get_required_test_cases(agent_type: str) -> list:
    """Retorna os test cases obrigatórios para um tipo de agente."""
    prompt_data = load_prompt(agent_type)
    return prompt_data.get("required_test_cases", [])


def get_required_variables(agent_type: str) -> list:
    """Retorna as variáveis obrigatórias para renderizar o prompt."""
    prompt_data = load_prompt(agent_type)
    return prompt_data.get("required_variables", [])


def list_available_prompts() -> list:
    """Lista todos os prompts disponíveis."""
    return [
        {
            "agent_type": agent_type,
            "name": load_prompt(agent_type)["name"],
            "description": load_prompt(agent_type)["description"],
        }
        for agent_type in PROMPT_FILES.keys()
    ]


def validate_variables(agent_type: str, variables: Dict[str, Any]) -> tuple[bool, list]:
    """
    Valida se todas as variáveis obrigatórias estão presentes.
    Retorna (is_valid, missing_variables).
    """
    required = get_required_variables(agent_type)
    flat_vars = _flatten_dict(variables)

    missing = [var for var in required if var not in flat_vars]
    return len(missing) == 0, missing


# Pre-load all prompts on module import
def _preload_prompts():
    for agent_type in PROMPT_FILES:
        try:
            load_prompt(agent_type)
        except Exception as e:
            logger.error(f"Failed to preload prompt {agent_type}: {e}")


_preload_prompts()