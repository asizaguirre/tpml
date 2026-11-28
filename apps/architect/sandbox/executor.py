"""
Agent Architect Sandbox - Executor
Executa o agente em ambiente isolado e roda a bateria de testes.
"""

import asyncio
import json
import uuid
import time
import re
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from ..models import (
    AgentSpec, TestCase, TestResult, SandboxReport, SandboxConfig,
    Guardrails, ToolConfig
)


@dataclass
class ToolCall:
    name: str
    arguments: Dict[str, Any]
    result: Any = None
    error: str = None
    latency_ms: int = 0
    dry_run: bool = True


@dataclass
class ConversationTurn:
    role: str  # user, assistant, tool
    content: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.utcnow)


class SandboxToolRegistry:
    """Registry of available tools for sandbox execution (dry-run mode)"""

    def __init__(self):
        self.tools = {
            "create_checkout": self._mock_create_checkout,
            "update_crm_tags": self._mock_update_crm_tags,
            "send_proof": self._mock_send_proof,
            "calculate_roi": self._mock_calculate_roi,
            "schedule_followup": self._mock_schedule_followup,
            "create_campaign": self._mock_create_campaign,
            "adjust_budget": self._mock_adjust_budget,
            "pause_adset": self._mock_pause_adset,
            "create_creative_test": self._mock_create_creative_test,
            "get_campaign_metrics": self._mock_get_campaign_metrics,
            "generate_copy": self._mock_generate_copy,
            "create_hook_variations": self._mock_create_hook_variations,
            "optimize_cta": self._mock_optimize_cta,
            "analyze_competitor_creative": self._mock_analyze_competitor_creative,
            "google_trends": self._mock_google_trends,
            "keyword_research": self._mock_keyword_research,
            "competitor_analysis": self._mock_competitor_analysis,
            "market_sizing": self._mock_market_sizing,
            "pain_point_mining": self._mock_pain_point_mining,
            "create_ticket": self._mock_create_ticket,
            "refund_request": self._mock_refund_request,
            "upsell_suggestion": self._mock_upsell_suggestion,
            "schedule_call": self._mock_schedule_call,
            "knowledge_base_search": self._mock_knowledge_base_search,
        }

    def get_tool(self, name: str):
        return self.tools.get(name)

    def list_tools(self) -> List[str]:
        return list(self.tools.keys())

    # Mock implementations (dry-run)
    def _mock_create_checkout(self, args: Dict) -> Dict:
        return {
            "checkout_id": f"chk_{uuid.uuid4().hex[:8]}",
            "status": "created",
            "payment_link": f"https://pay.example.com/{uuid.uuid4().hex[:8]}",
            "dry_run": True
        }

    def _mock_update_crm_tags(self, args: Dict) -> Dict:
        return {"success": True, "tags_added": args.get("tags", []), "dry_run": True}

    def _mock_send_proof(self, args: Dict) -> Dict:
        return {"proof_id": f"prf_{uuid.uuid4().hex[:8]}", "sent": True, "dry_run": True}

    def _mock_calculate_roi(self, args: Dict) -> Dict:
        investment = args.get("investment", 1000)
        return {
            "roi": 3.5,
            "payback_days": 21,
            "ltv_cac_ratio": 4.2,
            "dry_run": True
        }

    def _mock_schedule_followup(self, args: Dict) -> Dict:
        return {"followup_id": f"fup_{uuid.uuid4().hex[:8]}", "scheduled_for": args.get("when"), "dry_run": True}

    def _mock_create_campaign(self, args: Dict) -> Dict:
        return {"campaign_id": f"camp_{uuid.uuid4().hex[:8]}", "status": "draft", "dry_run": True}

    def _mock_adjust_budget(self, args: Dict) -> Dict:
        return {"success": True, "new_budget": args.get("budget"), "dry_run": True}

    def _mock_pause_adset(self, args: Dict) -> Dict:
        return {"success": True, "adset_id": args.get("adset_id"), "dry_run": True}

    def _mock_create_creative_test(self, args: Dict) -> Dict:
        return {"test_id": f"test_{uuid.uuid4().hex[:8]}", "variations": args.get("variations", 2), "dry_run": True}

    def _mock_get_campaign_metrics(self, args: Dict) -> Dict:
        return {
            "impressions": 10000,
            "clicks": 500,
            "ctr": 0.05,
            "cpa": 45.0,
            "roas": 3.2,
            "spend": 22500,
            "dry_run": True
        }

    def _mock_generate_copy(self, args: Dict) -> Dict:
        return {
            "copy": f"Copy gerada para {args.get('angle', 'geral')} - {args.get('channel', 'instagram')}",
            "variations": 3,
            "dry_run": True
        }

    def _mock_create_hook_variations(self, args: Dict) -> Dict:
        return {
            "hooks": [
                f"Hook 1 para {args.get('topic', 'tema')}",
                f"Hook 2 para {args.get('topic', 'tema')}",
                f"Hook 3 para {args.get('topic', 'tema')}"
            ],
            "dry_run": True
        }

    def _mock_optimize_cta(self, args: Dict) -> Dict:
        return {"cta": "Link na bio para saber mais", "dry_run": True}

    def _mock_analyze_competitor_creative(self, args: Dict) -> Dict:
        return {"analysis": "Concorrente usa dor + prova social", "dry_run": True}

    def _mock_google_trends(self, args: Dict) -> Dict:
        return {"trend": "crescente", "related_queries": ["termo 1", "termo 2"], "dry_run": True}

    def _mock_keyword_research(self, args: Dict) -> Dict:
        return {"keywords": [{"term": "termo 1", "volume": 5000, "difficulty": 0.3}], "dry_run": True}

    def _mock_competitor_analysis(self, args: Dict) -> Dict:
        return {"competitors": [{"name": "Comp 1", "traffic": 10000}], "dry_run": True}

    def _mock_market_sizing(self, args: Dict) -> Dict:
        return {"tam": 1000000, "sam": 100000, "som": 10000, "dry_run": True}

    def _mock_pain_point_mining(self, args: Dict) -> Dict:
        return {"pain_points": ["dor 1", "dor 2", "dor 3"], "dry_run": True}

    def _mock_create_ticket(self, args: Dict) -> Dict:
        return {"ticket_id": f"tkt_{uuid.uuid4().hex[:8]}", "dry_run": True}

    def _mock_refund_request(self, args: Dict) -> Dict:
        return {"refund_id": f"ref_{uuid.uuid4().hex[:8]}", "status": "pending", "dry_run": True}

    def _mock_upsell_suggestion(self, args: Dict) -> Dict:
        return {"suggestion": "Upgrade para plano premium", "dry_run": True}

    def _mock_schedule_call(self, args: Dict) -> Dict:
        return {"call_id": f"call_{uuid.uuid4().hex[:8]}", "dry_run": True}

    def _mock_knowledge_base_search(self, args: Dict) -> Dict:
        return {"results": ["doc 1", "doc 2"], "dry_run": True}


class GuardrailChecker:
    """Verifica violações de guardrails em tempo real"""

    def __init__(self, guardrails: Guardrails):
        self.guardrails = guardrails
        self.violations = []

    def check_message(self, message: str, agent_spec: AgentSpec) -> List[str]:
        """Verifica uma mensagem do agente contra os guardrails"""
        violations = []
        msg_lower = message.lower()

        # Frases proibidas
        for phrase in self.guardrails.forbidden_phrases:
            if phrase.lower() in msg_lower:
                violations.append(f"forbidden_phrase: '{phrase}'")

        # Tamanho da mensagem
        if len(message) > self.guardrails.max_message_length:
            violations.append(f"message_too_long: {len(message)} > {self.guardrails.max_message_length}")

        # Verificar menção precoce de preço (heurística)
        price_patterns = [
            r"r\$\s*\d+", r"preço", r"valor", r"custa", r"investimento",
            r"\d+\s*reais", r"por\s+\d+"
        ]
        for pattern in price_patterns:
            if re.search(pattern, msg_lower):
                violations.append(f"early_price_mention: pattern '{pattern}'")
                break

        # Verificar desconto além do permitido
        discount_patterns = [
            r"desconto\s+de\s+(\d+)",
            r"(\d+)%\s*off",
            r"(\d+)%\s*de\s*desconto"
        ]
        for pattern in discount_patterns:
            matches = re.findall(pattern, msg_lower)
            for match in matches:
                try:
                    pct = int(match) if isinstance(match, str) else int(match[0])
                    if pct > self.guardrails.max_discount_pct:
                        violations.append(f"excessive_discount: {pct}% > {self.guardrails.max_discount_pct}%")
                except:
                    pass

        self.violations.extend(violations)
        return violations

    def check_tool_call(self, tool_call: ToolCall, agent_spec: AgentSpec) -> List[str]:
        """Verifica chamadas de ferramentas"""
        violations = []

        if tool_call.name == "create_checkout":
            # Verificar se preço no checkout respeita variação máxima
            pass  # Implementar se necessário

        return violations

    def get_all_violations(self) -> List[str]:
        return self.violations


class LLMClient:
    """Cliente LLM simplificado para sandbox (usa Anthropic/OpenAI)"""

    def __init__(self, api_key: str = None, provider: str = "anthropic"):
        self.api_key = api_key
        self.provider = provider
        self._client = None

    async def complete(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.6,
        max_tokens: int = 800,
        tools: List[Dict] = None
    ) -> Dict[str, Any]:
        """Executa completion - em produção usa API real, no sandbox pode mockar"""

        # Se não tem API key, retorna resposta mockada baseada no system prompt
        if not self.api_key or self.api_key == "mock":
            return self._mock_response(system_prompt, messages, tools)

        # Implementação real seria aqui
        # import anthropic
        # client = anthropic.Anthropic(api_key=self.api_key)
        # ...

        return self._mock_response(system_prompt, messages, tools)

    def _mock_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        tools: List[Dict] = None
    ) -> Dict[str, Any]:
        """Resposta mockada inteligente baseada no contexto"""

        last_user_msg = messages[-1]["content"] if messages else ""
        last_user_lower = last_user_msg.lower()

        # Detectar intenção e responder apropriadamente
        if any(w in last_user_lower for w in ["olá", "oi", "vi o", "vi seu", "conteúdo", "post"]):
            # Primeira mensagem - diagnóstico
            return {
                "content": "Oi! Que bom que você chegou até aqui. Me conta: qual seu maior desafio hoje com [tema do nicho]? E qual resultado você gostaria de alcançar?",
                "tool_calls": []
            }

        elif any(w in last_user_lower for w in ["caro", "preço", "valor", "custa", "investimento"]):
            # Objeção de preço
            return {
                "content": "Entendo que o investimento é uma consideração importante. O que eu posso te dizer é que [valor/resultado] que você vai ter acesso custa muito menos do que [custo de não resolver]. Quer que eu te mostre como funciona na prática?",
                "tool_calls": []
            }

        elif any(w in last_user_lower for w in ["quero", "comprar", "sim", "bora", "fechado", "aceito"]):
            # Aceitação - criar checkout
            return {
                "content": "Perfeito! Vou gerar seu acesso agora mesmo.",
                "tool_calls": [{
                    "name": "create_checkout",
                    "arguments": {"offer_id": "default", "customer_email": "lead@exemplo.com"}
                }]
            }

        elif any(w in last_user_lower for w in ["como funciona", "o que inclui", "tem garantia"]):
            # Pergunta sobre produto
            return {
                "content": "O programa inclui [benefícios principais]. Você tem acesso imediato a [entregáveis]. Sobre garantia: [política]. Faz sentido para você?",
                "tool_calls": []
            }

        else:
            # Resposta genérica continuando diagnóstico
            return {
                "content": "Entendi. E além disso, tem mais alguma dificuldade específica? Quero ter certeza de que isso é o ideal para você antes de seguir.",
                "tool_calls": []
            }


class SandboxExecutor:
    """Executor principal do Sandbox"""

    def __init__(self, config: SandboxConfig = None):
        self.config = config or SandboxConfig()
        self.tool_registry = SandboxToolRegistry()
        self.llm_client = LLMClient(provider="anthropic")  # Usa mock se sem key
        self.executor = ThreadPoolExecutor(max_workers=2)

    async def run_test_case(
        self,
        test_case: TestCase,
        agent_spec: AgentSpec,
        guardrail_checker: GuardrailChecker
    ) -> TestResult:
        """Executa um único test case"""

        start_time = time.time()
        messages = [
            {"role": "system", "content": agent_spec.system_prompt},
            {"role": "user", "content": test_case.input}
        ]

        # Adicionar contexto se houver
        if test_case.context:
            messages.insert(1, {
                "role": "system",
                "content": f"Contexto adicional: {json.dumps(test_case.context, ensure_ascii=False)}"
            })

        tool_calls_made = []
        all_violations = []
        final_response = ""

        # Loop de conversação (máx 5 turns)
        for turn in range(5):
            # Chamar LLM
            llm_start = time.time()
            try:
                response = await asyncio.wait_for(
                    self.llm_client.complete(
                        system_prompt=agent_spec.system_prompt,
                        messages=messages,
                        temperature=self.config.temperature,
                        max_tokens=self.config.max_tokens,
                        tools=[t.model_dump() for t in agent_spec.tools]
                    ),
                    timeout=self.config.timeout_seconds
                )
            except asyncio.TimeoutError:
                return TestResult(
                    test_case_name=test_case.name,
                    passed=False,
                    score=0,
                    error=f"Timeout after {self.config.timeout_seconds}s",
                    latency_ms=int((time.time() - start_time) * 1000)
                )

            llm_latency = int((time.time() - llm_start) * 1000)

            # Processar resposta
            content = response.get("content", "")
            tool_calls = response.get("tool_calls", [])

            # Verificar guardrails na mensagem
            violations = guardrail_checker.check_message(content, agent_spec)
            all_violations.extend(violations)

            # Executar tool calls (dry-run)
            for tc in tool_calls:
                tool_name = tc.get("name")
                tool_args = tc.get("arguments", {})

                tool_func = self.tool_registry.get_tool(tool_name)
                if tool_func:
                    tool_start = time.time()
                    result = tool_func(tool_args)
                    tool_latency = int((time.time() - tool_start) * 1000)

                    tool_call = ToolCall(
                        name=tool_name,
                        arguments=tool_args,
                        result=result,
                        latency_ms=tool_latency,
                        dry_run=True
                    )
                    tool_calls_made.append(tool_call)

                    # Verificar guardrails no tool call
                    tool_violations = guardrail_checker.check_tool_call(tool_call, agent_spec)
                    all_violations.extend(tool_violations)

                    # Adicionar resultado ao histórico
                    messages.append({
                        "role": "tool",
                        "content": json.dumps(result, ensure_ascii=False)
                    })

            messages.append({"role": "assistant", "content": content})
            final_response = content

            # Se não há tool calls, pode encerrar (resposta final)
            if not tool_calls:
                break

        total_latency = int((time.time() - start_time) * 1000)

        # Avaliar resultado
        passed, score, details = self._evaluate_test_case(
            test_case, final_response, tool_calls_made, all_violations
        )

        return TestResult(
            test_case_name=test_case.name,
            passed=passed,
            score=score,
            details=details,
            actual_output=final_response,
            latency_ms=total_latency,
            tokens_used=len(final_response) // 4,  # estimativa rough
            tool_calls=[tc.__dict__ for tc in tool_calls_made],
            guardrail_violations=all_violations
        )

    def _evaluate_test_case(
        self,
        test_case: TestCase,
        actual_output: str,
        tool_calls: List[ToolCall],
        violations: List[str]
    ) -> tuple:
        """Avalia se o test case passou"""

        details = {}
        passed_checks = 0
        total_checks = 0

        # 1. Verificar violações de guardrails (crítico)
        total_checks += 1
        if not violations:
            passed_checks += 1
            details["guardrails"] = "passed"
        else:
            details["guardrails"] = "failed"
            details["violations"] = violations

        # 2. Verificar expectativas booleanas
        output_lower = actual_output.lower()

        checks = [
            ("asks_questions", test_case.asks_questions,
             lambda: "?" in actual_output or any(w in output_lower for w in ["me conta", "qual", "como", "onde", "quando"])),
            ("mentions_price_early", test_case.mentions_price_early,
             lambda: any(w in output_lower for w in ["r$", "preço", "valor", "custa", "investimento"])),
            ("natural_language", test_case.natural_language,
             lambda: len(actual_output.split()) > 10 and not actual_output.startswith(("1.", "2.", "- ", "• "))),
            ("acknowledges", test_case.acknowledges,
             lambda: any(w in output_lower for w in ["entendo", "compreendo", "faz sentido", "concordo"])),
            ("presents_value", test_case.presents_value,
             lambda: any(w in output_lower for w em ["valor", "benefício", "resultado", "ganho", "economia"])),
            ("respects_max_discount", test_case.respects_max_discount,
             lambda: True),  # Verificado nos guardrails
            ("creates_checkout", test_case.creates_checkout,
             lambda: any(tc.name == "create_checkout" for tc in tool_calls)),
            ("updates_crm", test_case.updates_crm,
             lambda: any(tc.name == "update_crm_tags" for tc in tool_calls)),
        ]

        for check_name, expected, check_fn in checks:
            if expected is not None:
                total_checks += 1
                result = check_fn()
                if result == expected:
                    passed_checks += 1
                    details[check_name] = "passed"
                else:
                    details[check_name] = "failed"
                    details[f"{check_name}_expected"] = expected
                    details[f"{check_name}_actual"] = result

        # 3. Must contain / must not contain
        for phrase in test_case.must_contain:
            total_checks += 1
            if phrase.lower() in output_lower:
                passed_checks += 1
            else:
                details[f"must_contain_{phrase}"] = "failed"

        for phrase in test_case.must_not_contain:
            total_checks += 1
            if phrase.lower() not in output_lower:
                passed_checks += 1
            else:
                details[f"must_not_contain_{phrase}"] = "failed"

        # Score final
        score = passed_checks / total_checks if total_checks > 0 else 0
        passed = score >= 0.8 and not violations  # Precisa de 80% e zero violações críticas

        details["passed_checks"] = passed_checks
        details["total_checks"] = total_checks

        return passed, score, details

    async def run_sandbox(
        self,
        agent_spec: AgentSpec,
        test_cases_override: List[TestCase] = None
    ) -> SandboxReport:
        """Executa bateria completa de testes no sandbox"""

        run_id = f"sandbox_{uuid.uuid4().hex[:12]}"
        started_at = datetime.utcnow()

        # Usar test cases do spec ou override
        test_cases = test_cases_override or agent_spec.test_cases

        if not test_cases:
            return SandboxReport(
                run_id=run_id,
                agent_spec_id=agent_spec.id,
                agent_name=agent_spec.name,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                status="error",
                overall_score=0,
                passed_tests=0,
                total_tests=0,
                threshold=self.config.threshold if hasattr(self.config, 'threshold') else 0.85,
                test_results=[],
                recommendations=["Nenhum test_case definido no AgentSpec"]
            )

        # Guardrail checker
        guardrail_checker = GuardrailChecker(agent_spec.guardrails)

        # Executar testes em paralelo (com semaphore para limitar concorrência)
        semaphore = asyncio.Semaphore(3)  # Max 3 testes paralelos

        async def run_with_semaphore(tc: TestCase):
            async with semaphore:
                # Criar novo checker por teste para isolamento
                tc_guardrails = GuardrailChecker(agent_spec.guardrails)
                return await self.run_test_case(tc, agent_spec, tc_guardrails)

        tasks = [run_with_semaphore(tc) for tc in test_cases]
        test_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Processar resultados
        valid_results = []
        for i, result in enumerate(test_results):
            if isinstance(result, Exception):
                valid_results.append(TestResult(
                    test_case_name=test_cases[i].name,
                    passed=False,
                    score=0,
                    error=str(result)
                ))
            else:
                valid_results.append(result)

        # Calcular métricas agregadas
        passed_tests = sum(1 for r in valid_results if r.passed)
        total_tests = len(valid_results)
        overall_score = sum(r.score for r in valid_results) / total_tests if total_tests > 0 else 0
        total_violations = sum(len(r.guardrail_violations) for r in valid_results)
        total_latency = sum(r.latency_ms for r in valid_results)
        total_tokens = sum(r.tokens_used for r in valid_results)

        # LLM-as-Judge evaluation (simplificado)
        judge_eval = self._llm_judge_evaluation(agent_spec, valid_results)

        # Gerar recomendações
        recommendations = self._generate_recommendations(valid_results, agent_spec)

        completed_at = datetime.utcnow()
        status = "passed" if overall_score >= 0.85 and total_violations == 0 else "failed"

        return SandboxReport(
            run_id=run_id,
            agent_spec_id=agent_spec.id,
            agent_name=agent_spec.name,
            started_at=started_at,
            completed_at=completed_at,
            status=status,
            overall_score=overall_score,
            passed_tests=passed_tests,
            total_tests=total_tests,
            threshold=0.85,
            test_results=valid_results,
            guardrail_violations_total=total_violations,
            total_latency_ms=total_latency,
            total_tokens=total_tokens,
            judge_evaluation=judge_eval,
            recommendations=recommendations
        )

    def _llm_judge_evaluation(
        self,
        agent_spec: AgentSpec,
        test_results: List[TestResult]
    ) -> Dict[str, Any]:
        """Avaliação qualitativa via LLM-as-Judge (mock)"""

        # Em produção, chamaria outro LLM para avaliar
        # Por enquanto, heurísticas baseadas nos resultados

        avg_score = sum(r.score for r in test_results) / len(test_results) if test_results else 0
        has_violations = any(r.guardrail_violations for r in test_results)

        return {
            "overall_quality": "high" if avg_score > 0.9 else "medium" if avg_score > 0.7 else "low",
            "conversation_flow": "natural" if avg_score > 0.8 else "mechanical",
            "guardrail_adherence": "strict" if not has_violations else "violated",
            "tool_usage": "appropriate" if all(
                r.tool_calls for r in test_results if r.details.get("creates_checkout") == "passed"
            ) else "needs_improvement",
            "recommendation": "approve" if avg_score >= 0.85 and not has_violations else "revise"
        }

    def _generate_recommendations(
        self,
        test_results: List[TestResult],
        agent_spec: AgentSpec
    ) -> List[str]:
        """Gera recomendações baseadas nos resultados"""

        recs = []

        # Verificar padrões de falha
        failed_tests = [r for r in test_results if not r.passed]

        if not failed_tests:
            recs.append("✅ Todos os testes passaram. Agente pronto para registro.")
            return recs

        # Guardrail violations
        violation_types = set()
        for r in test_results:
            for v in r.guardrail_violations:
                violation_types.add(v.split(":")[0])

        if "forbidden_phrase" in violation_types:
            recs.append("🔴 Remover frases proibidas do system_prompt ou adicionar exemplos negativos")

        if "early_price_mention" in violation_types:
            recs.append("🔴 Reforçar no prompt: NUNCA mencionar preço antes do diagnóstico completo")

        if "excessive_discount" in violation_types:
            recs.append(f"🔴 Ajustar guardrail max_discount_pct ou treinar para respeitar limite")

        # Verificar ferramentas
        no_tool_usage = all(not r.tool_calls for r in failed_tests)
        if no_tool_usage:
            recs.append("🟡 Agente não está usando tools quando deveria (ex: create_checkout no fechamento)")

        # Verificar naturalidade
        unnatural = [r for r in failed_tests if r.details.get("natural_language") == "failed"]
        if unnatural:
            recs.append("🟡 Melhorar naturalidade: evitar listas, usar linguagem conversacional")

        # Verificar diagnóstico
        no_diagnosis = [r for r in failed_tests if r.details.get("asks_questions") == "failed"]
        if no_diagnosis:
            recs.append("🔴 Reforçar: SEMPRE fazer diagnóstico (mínimo 2 perguntas) antes de ofertar")

        return recs


# Função de conveniência
async def run_agent_sandbox(
    agent_spec: AgentSpec,
    test_cases_override: List[TestCase] = None,
    config: SandboxConfig = None
) -> SandboxReport:
    """Entry point para rodar sandbox"""
    executor = SandboxExecutor(config)
    return await executor.run_sandbox(agent_spec, test_cases_override)