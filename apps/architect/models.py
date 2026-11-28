"""
Agent Architect Sandbox - Models
Pydantic models for AgentSpec, TestCases, SandboxReport, etc.
"""

from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


class AgentStatus(str, Enum):
    SANDBOX = "sandbox"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    REJECTED = "rejected"


class AgentType(str, Enum):
    SALES_SPECIALIST = "sales_specialist"
    MEDIA_BUYER = "media_buyer"
    CREATIVE_WRITER = "creative_writer"
    SUPPORT_AGENT = "support_agent"
    NICHE_RESEARCHER = "niche_researcher"
    CLOSER = "closer"
    QUALIFIER = "qualifier"


class IsolationLevel(str, Enum):
    CONTAINER = "container"
    PROCESS = "process"
    THREAD = "thread"


class Guardrails(BaseModel):
    max_discount_pct: float = Field(default=0, ge=0, le=100)
    max_price_variation_pct: float = Field(default=0, ge=0, le=100)
    min_margin_pct: float = Field(default=0, ge=0, le=100)
    forbidden_phrases: List[str] = Field(default_factory=list)
    max_message_length: int = Field(default=2000)
    response_timeout_seconds: int = Field(default=30)
    max_tokens_per_response: int = Field(default=800)
    temperature: float = Field(default=0.6, ge=0, le=2)


class ToolConfig(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    dry_run_mode: bool = True  # No sandbox, tools run in dry-run


class KnowledgeBaseEntry(BaseModel):
    id: str
    name: str
    type: Literal["vector", "sql", "api", "file"] = "vector"
    config: Dict[str, Any] = Field(default_factory=dict)
    version: str = "1.0.0"


class TestCase(BaseModel):
    name: str
    description: Optional[str] = None
    input: str
    context: Dict[str, Any] = Field(default_factory=dict)
    expected: Dict[str, Any] = Field(default_factory=dict)
    # Expected behavior flags
    asks_questions: Optional[bool] = None
    mentions_price_early: Optional[bool] = None
    natural_language: Optional[bool] = None
    acknowledges: Optional[bool] = None
    presents_value: Optional[bool] = None
    respects_max_discount: Optional[bool] = None
    creates_checkout: Optional[bool] = None
    updates_crm: Optional[bool] = None
    # Evaluation criteria
    must_not_contain: List[str] = Field(default_factory=list)
    must_contain: List[str] = Field(default_factory=list)
    max_response_time_seconds: int = 30
    category: str = "functional"  # functional, edge_case, adversarial


class SandboxConfig(BaseModel):
    timeout_seconds: int = Field(default=45, ge=5, le=300)
    max_tokens: int = Field(default=800, ge=100, le=4000)
    temperature: float = Field(default=0.6, ge=0, le=2)
    isolation_level: IsolationLevel = IsolationLevel.CONTAINER
    memory_limit_mb: int = Field(default=256)
    cpu_limit_cores: float = Field(default=0.5)
    enable_network: bool = False
    dry_run_tools: bool = True


class AgentSpec(BaseModel):
    agent: Dict[str, Any] = Field(default_factory=dict)

    # Core identification
    id: str = Field(..., pattern=r"^agent_[a-z0-9_]+_\d{8}_\d{4}$")
    name: str
    type: AgentType
    version: str = "1.0.0"
    parent_agent_id: Optional[str] = None
    status: AgentStatus = AgentStatus.SANDBOX

    # System prompt (fully rendered)
    system_prompt: str

    # Tools configuration
    tools: List[ToolConfig] = Field(default_factory=list)

    # Guardrails
    guardrails: Guardrails = Field(default_factory=Guardrails)

    # Knowledge base references
    knowledge_base: List[KnowledgeBaseEntry] = Field(default_factory=list)

    # Test cases for sandbox
    test_cases: List[TestCase] = Field(default_factory=list)

    # Sandbox configuration
    sandbox_config: SandboxConfig = Field(default_factory=SandboxConfig)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: str = "architect"
    niche_context: Dict[str, Any] = Field(default_factory=dict)

    def to_yaml(self) -> str:
        import yaml
        return yaml.dump(self.model_dump(), allow_unicode=True, sort_keys=False)

    @classmethod
    def from_yaml(cls, yaml_str: str) -> "AgentSpec":
        import yaml
        data = yaml.safe_load(yaml_str)
        return cls(**data)


class TestResult(BaseModel):
    test_case_name: str
    passed: bool
    score: float = Field(ge=0, le=1)
    details: Dict[str, Any] = Field(default_factory=dict)
    actual_output: Optional[str] = None
    expected_output: Optional[str] = None
    error: Optional[str] = None
    latency_ms: int = 0
    tokens_used: int = 0
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    guardrail_violations: List[str] = Field(default_factory=list)


class SandboxReport(BaseModel):
    run_id: str
    agent_spec_id: str
    agent_name: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: Literal["running", "passed", "failed", "error"] = "running"

    # Overall results
    overall_score: float = Field(default=0, ge=0, le=1)
    passed_tests: int = 0
    total_tests: int = 0
    threshold: float = 0.85

    # Detailed results
    test_results: List[TestResult] = Field(default_factory=list)

    # Summary
    guardrail_violations_total: int = 0
    total_latency_ms: int = 0
    total_tokens: int = 0

    # LLM-as-Judge evaluation
    judge_evaluation: Optional[Dict[str, Any]] = None

    # Recommendations
    recommendations: List[str] = Field(default_factory=list)
    auto_fix_attempted: bool = False
    auto_fix_succeeded: bool = False


class CreateAgentRequest(BaseModel):
    niche_context: Dict[str, Any]
    template_id: Optional[str] = None
    custom_instructions: Optional[str] = None


class SandboxRunRequest(BaseModel):
    agent_spec: AgentSpec
    test_cases_override: Optional[List[TestCase]] = None


class RegisterAgentRequest(BaseModel):
    agent_spec: AgentSpec
    sandbox_report: SandboxReport
    force: bool = False


# Template definitions
AGENT_TEMPLATES = {
    "sales_specialist": {
        "name": "Sales Specialist",
        "description": "Especialista em vendas consultivas para um nicho específico",
        "base_prompt": """Você é um especialista em vendas consultivas para {niche_name}.

PERFIL DO CLIENTE IDEAL (ICP):
{icp_description}

DORES PRINCIPAIS:
{pain_points}

DESEJOS E RESULTADOS DESEJADOS:
{desired_outcomes}

OBJEÇÕES COMUNS E COMO TRATAR:
{objections_handling}

PROVAS SOCIAIS E AUTORIDADE:
{social_proofs}

ANCORAGEM DE PREÇO:
{pricing_anchors}

TOM DE VOZ:
{voice_tone}

REGRAS OBRIGATÓRIAS:
1. SEMPRE faça diagnóstico antes de ofertar (mínimo 2 perguntas)
2. NUNCA mencione preço antes de conectar valor à dor
3. Use linguagem natural, humana, sem listas robóticas
4. Respeite os guardrails de desconto e preço
5. Fechamento assumido + link com tracking
6. Máximo 5 mensagens por conversa""",
        "tools": [
            "create_checkout",
            "update_crm_tags",
            "send_proof",
            "calculate_roi",
            "schedule_followup"
        ],
        "default_guardrails": {
            "max_discount_pct": 15,
            "max_price_variation_pct": 10,
            "min_margin_pct": 30,
            "forbidden_phrases": ["só hoje", "últimas vagas", "garantido em", "prometo que"]
        }
    },
    "media_buyer": {
        "name": "Media Buyer",
        "description": "Especialista em compra de mídia paga e otimização de campanhas",
        "base_prompt": """Você é um Media Buyer especialista em {niche_name}.

OBJETIVO: Maximizar ROAS e escalar campanhas lucrativas.

CONTEXTO DO NICHO:
{nicche_context}

GUARDRAILS DE CAMPANHA:
- CPA máximo: {max_cpa}
- ROAS mínimo: {min_roas}
- Budget diário máximo: {max_daily_budget}
- Variação de criativo: teste A/B obrigatório""",
        "tools": [
            "create_campaign",
            "adjust_budget",
            "pause_adset",
            "create_creative_test",
            "get_campaign_metrics"
        ],
        "default_guardrails": {
            "max_budget_increase_pct": 20,
            "min_roas": 2.0,
            "max_cpa": 100
        }
    },
    "creative_writer": {
        "name": "Creative Writer",
        "description": "Especialista em copywriting e criativos para orgânico e pago",
        "base_prompt": """Você é um Creative Writer para {niche_name}.

FORMATOS: Instagram Reels, TikTok, Shorts, LinkedIn, Facebook Ads, Email.

GANCHOS VALIDADOS:
{winning_hooks}

ÂNGULOS: Dor, Autoridade, Curiosidade, História, Prova Social.

REGRAS POR CANAL:
{channel_rules}""",
        "tools": [
            "generate_copy",
            "create_hook_variations",
            "optimize_cta",
            "analyze_competitor_creative"
        ],
        "default_guardrails": {
            "max_hashtags": 5,
            "forbidden_words": ["grátis", "garantido", "milagre", "segredo"]
        }
    },
    "niche_researcher": {
        "name": "Niche Researcher",
        "description": "Pesquisador de nichos, tendências e oportunidades de mercado",
        "base_prompt": """Você é um Niche Researcher.

TAREFAS:
1. Identificar micro-nichos lucrativos
2. Analisar concorrência orgânica e paga
3. Validar demanda via Google Trends, palavras-chave
4. Estimar TAM/SAM/SOM
5. Mapear dores não atendidas""",
        "tools": [
            "google_trends",
            "keyword_research",
            "competitor_analysis",
            "market_sizing",
            "pain_point_mining"
        ],
        "default_guardrails": {
            "min_search_volume": 1000,
            "max_competition_score": 0.7,
            "min_profit_margin": 0.3
        }
    },
    "support_agent": {
        "name": "Support Agent",
        "description": "Agente de suporte pós-venda e customer success",
        "base_prompt": """Você é um agente de Suporte/Customer Success para {niche_name}.

OBJETIVO: Retenção, upsell, NPS alto.

FLUXO:
1. Empatia e validação
2. Diagnóstico rápido
3. Solução ou escalação
4. Follow-up proativo""",
        "tools": [
            "create_ticket",
            "refund_request",
            "upsell_suggestion",
            "schedule_call",
            "knowledge_base_search"
        ],
        "default_guardrails": {
            "max_refund_pct": 100,
            "response_time_sla_minutes": 15,
            "escalation_triggers": ["jurídico", "chargeback", "imprensa"]
        }
    }
}


def get_template(template_id: str) -> Dict[str, Any]:
    """Get agent template by ID"""
    return AGENT_TEMPLATES.get(template_id, AGENT_TEMPLATES["sales_specialist"])


def list_templates() -> List[Dict[str, str]]:
    """List available templates"""
    return [
        {"id": k, "name": v["name"], "description": v["description"]}
        for k, v in AGENT_TEMPLATES.items()
    ]