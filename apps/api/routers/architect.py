"""FastAPI Router for Agent Architect Sandbox"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Header
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import uuid
from datetime import datetime

from packages.agent_framework.architect import (
    ArchitectAgent, AgentSpec, TestCase, SandboxResult, EvaluationResult,
    InMemoryAgentRegistry, InMemoryContextStore, AgentStatus,
    get_template, list_templates, AGENT_TEMPLATES
)
from packages.agent_framework.architect.sandbox import AgentSandbox
from packages.agent_framework.architect.evaluator import SandboxEvaluator


router = APIRouter(prefix="/v1/architect", tags=["Architect"])

# Global instances (em produção usar dependency injection)
_agent_registry = InMemoryAgentRegistry()
_context_store = InMemoryContextStore()
_architect_agent: Optional[ArchitectAgent] = None
_sandbox_executor: Optional[AgentSandbox] = None
_evaluator: Optional[SandboxEvaluator] = None

# Sandbox runs storage
_sandbox_runs: Dict[str, Dict[str, Any]] = {}


# ==================== DEPENDENCIES ====================

async def get_llm_client(authorization: str = Header(...)):
    """Extract and validate API key"""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Invalid auth header")
    token = authorization[7:]
    # Em produção, validar contra chave real
    if token not in ("dev-key-change-me", "test", "mock"):
        raise HTTPException(403, "Invalid API key")
    return token


def get_architect(llm_client: str = Depends(get_llm_client)) -> ArchitectAgent:
    """Get or create ArchitectAgent instance"""
    global _architect_agent
    if _architect_agent is None:
        # Usar mock LLM client para desenvolvimento
        from packages.agent_framework.architect.sandbox import LLMClient
        llm = LLMClient(api_key="mock")
        _architect_agent = ArchitectAgent(
            llm_client=llm,
            registry=_agent_registry,
            context_store=_context_store
        )
    return _architect_agent


def get_sandbox(llm_client: str = Depends(get_llm_client)) -> AgentSandbox:
    """Get sandbox executor"""
    global _sandbox_executor
    if _sandbox_executor is None:
        from packages.agent_framework.architect.sandbox import LLMClient
        llm = LLMClient(api_key="mock")
        _sandbox_executor = AgentSandbox(llm)
    return _sandbox_executor


def get_evaluator(llm_client: str = Depends(get_llm_client)) -> SandboxEvaluator:
    """Get evaluator"""
    global _evaluator
    if _evaluator is None:
        from packages.agent_framework.architect.sandbox import LLMClient
        llm = LLMClient(api_key="mock")
        _evaluator = SandboxEvaluator(llm)
    return _evaluator


# ==================== REQUEST/RESPONSE MODELS ====================

class CreateAgentRequest(BaseModel):
    validated_niche: Dict[str, Any]
    template_id: Optional[str] = None  # Override auto-selection


class SandboxRunRequest(BaseModel):
    agent_spec: Dict[str, Any]
    extra_scenarios: Optional[List[Dict[str, Any]]] = None


class AgentSpecResponse(BaseModel):
    id: str
    name: str
    type: str
    version: str
    status: str
    sandbox_score: Optional[float] = None
    created_at: Optional[str] = None


class SandboxRunResponse(BaseModel):
    run_id: str
    agent_id: str
    status: str
    overall_score: float
    passed_tests: int
    total_tests: int
    threshold: float = 0.85
    guardrail_violations: int
    recommendations: List[str]
    full_report: Optional[Dict[str, Any]] = None


# ==================== TEMPLATE ENDPOINTS ====================

@router.get("/templates")
async def list_templates_endpoint(api_key: str = Depends(get_llm_client)):
    """Lista templates disponíveis"""
    return {"templates": list_templates()}


@router.get("/templates/{template_id}")
async def get_template_endpoint(template_id: str, api_key: str = Depends(get_llm_client)):
    """Detalhes de um template específico"""
    template = AGENT_TEMPLATES.get(template_id)
    if not template:
        raise HTTPException(404, f"Template '{template_id}' não encontrado")
    return template


# ==================== ARCHITECT ENDPOINTS ====================

@router.post("/create-agent")
async def create_agent(
    request: CreateAgentRequest,
    background_tasks: BackgroundTasks,
    architect: ArchitectAgent = Depends(get_architect)
):
    """
    Cria um novo agente a partir de nicho validado.

    Fluxo completo: Template selection → Spec generation → Sandbox → Evaluation → Auto-fix → Registry
    """
    try:
        result = await architect.create_agent(request.validated_niche)
        return result
    except Exception as e:
        raise HTTPException(500, f"Erro ao criar agente: {str(e)}")


@router.post("/sandbox/run")
async def run_sandbox(
    request: SandboxRunRequest,
    sandbox: AgentSandbox = Depends(get_sandbox)
):
    """
    Executa apenas o Sandbox para um AgentSpec já existente.
    Útil para testar specs arbitrários sem passar pelo Architect.
    """
    try:
        # Parse agent spec
        agent_spec = AgentSpec(**request.agent_spec)

        # Run sandbox
        result = await sandbox.run(agent_spec, request.extra_scenarios)

        # Store run
        run_data = {
            "run_id": result.run_id,
            "agent_spec": request.agent_spec,
            "result": result.model_dump(),
            "created_at": datetime.utcnow().isoformat()
        }
        _sandbox_runs[result.run_id] = run_data

        return SandboxRunResponse(
            run_id=result.run_id,
            agent_id=result.agent_id,
            status="completed",
            overall_score=result.summary["passed"] / max(result.summary["total"], 1),
            passed_tests=result.summary["passed"],
            total_tests=result.summary["total"],
            guardrail_violations=result.summary.get("guardrail_violations", 0),
            recommendations=_generate_recommendations(result),
            full_report=result.model_dump()
        )
    except Exception as e:
        raise HTTPException(500, f"Erro no sandbox: {str(e)}")


@router.get("/sandbox/{run_id}")
async def get_sandbox_result(run_id: str, api_key: str = Depends(get_llm_client)):
    """Recupera resultado de uma execução anterior do sandbox"""
    run_data = _sandbox_runs.get(run_id)
    if not run_data:
        raise HTTPException(404, f"Sandbox run {run_id} não encontrado")
    return run_data


@router.get("/sandbox")
async def list_sandbox_runs(
    agent_id: Optional[str] = None,
    limit: int = 50,
    api_key: str = Depends(get_llm_client)
):
    """Lista execuções do sandbox"""
    runs = list(_sandbox_runs.values())

    if agent_id:
        runs = [r for r in runs if r.get("agent_spec", {}).get("id") == agent_id]

    runs.sort(key=lambda r: r["created_at"], reverse=True)
    return {"runs": runs[:limit]}


# ==================== AGENT REGISTRY ENDPOINTS ====================

@router.post("/agents/register")
async def register_agent(
    agent_spec: Dict[str, Any],
    api_key: str = Depends(get_llm_client)
):
    """Registra agente manualmente (após sandbox externo)"""
    spec = AgentSpec(**agent_spec)
    spec.status = AgentStatus.ACTIVE
    await _agent_registry.register(spec)
    await _context_store.notify_new_agent(spec)

    return {
        "success": True,
        "agent_id": spec.id,
        "status": "active"
    }


@router.get("/agents")
async def list_agents(
    status: Optional[str] = None,
    api_key: str = Depends(get_llm_client)
):
    """Lista agentes registrados"""
    agents = await _agent_registry.list_active()

    if status:
        agents = [a for a in agents if a.status.value == status]

    return {
        "agents": [
            AgentSpecResponse(
                id=a.id,
                name=a.name,
                type=a.type,
                version=a.version,
                status=a.status.value,
                sandbox_score=a.sandbox_score,
                created_at=a.created_at.isoformat() if a.created_at else None
            ).model_dump()
            for a in agents
        ]
    }


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str, api_key: str = Depends(get_llm_client)):
    """Detalhes de um agente"""
    agent = await _agent_registry.get(agent_id)
    if not agent:
        raise HTTPException(404, "Agente não encontrado")
    return agent.model_dump()


@router.post("/agents/{agent_id}/deprecate")
async def deprecate_agent(agent_id: str, api_key: str = Depends(get_llm_client)):
    """Marca agente como deprecated"""
    agent = await _agent_registry.get(agent_id)
    if not agent:
        raise HTTPException(404, "Agente não encontrado")

    agent.status = AgentStatus.DEPRECATED
    await _agent_registry.update(agent)

    return {"success": True, "agent_id": agent_id, "status": "deprecated"}


# ==================== CONTEXT STORE ENDPOINTS ====================

@router.get("/context/version")
async def get_context_version(api_key: str = Depends(get_llm_client)):
    """Versão atual do contexto global"""
    version = await _context_store.get_current_version()
    return {"context_version": version}


@router.post("/context/notify-new-agent")
async def notify_new_agent(
    agent_spec: Dict[str, Any],
    api_key: str = Depends(get_llm_client)
):
    """Notifica context store sobre novo agente (para integração externa)"""
    spec = AgentSpec(**agent_spec)
    await _context_store.notify_new_agent(spec)
    new_version = await _context_store.get_current_version()
    return {"success": True, "context_version": new_version}


# ==================== HEALTH ====================

@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "architect",
        "templates_count": len(AGENT_TEMPLATES),
        "registered_agents": len(await _agent_registry.list_active()),
        "sandbox_runs": len(_sandbox_runs)
    }


# ==================== HELPER ====================

def _generate_recommendations(result: SandboxResult) -> List[str]:
    """Gera recomendações baseadas nos resultados"""
    recs = []

    if result.summary["passed"] == result.summary["total"]:
        recs.append("✅ Todos os testes passaram. Agente pronto para registro.")
        return recs

    # Analisar falhas
    for r in result.results:
        if not r.get("passed"):
            violations = r.get("guardrail_violations", [])
            for v in violations:
                if "forbidden_phrase" in v:
                    recs.append("🔴 Remover frases proibidas do system_prompt")
                elif "early_price" in v:
                    recs.append("🔴 Reforçar: NUNCA mencionar preço antes do diagnóstico")
                elif "excessive_discount" in v:
                    recs.append("🔴 Ajustar guardrail max_discount_pct")

            if r.get("expected", {}).get("asks_questions") and not "?" in r.get("output", ""):
                recs.append("🔴 Reforçar: SEMPRE fazer diagnóstico (mínimo 2 perguntas)")

            if r.get("expected", {}).get("creates_checkout") and "checkout" not in r.get("output", "").lower():
                recs.append("🟡 Agente não usa create_checkout no fechamento")

    return list(set(recs))  # Deduplicar