"""Agent Architect Sandbox - LLM-as-Judge Evaluator"""

import json
from typing import Dict, Any, List
from .models import EvaluationResult, AgentSpec, SandboxResult


class SandboxEvaluator:
    """Evaluates sandbox results using LLM-as-Judge"""

    def __init__(self, llm_client):
        self.llm = llm_client

    async def evaluate(self, agent_spec: AgentSpec, sandbox_result: SandboxResult) -> EvaluationResult:
        """Evaluate sandbox results and return pass/fail with score"""

        # Prepare test results summary for the judge
        test_summaries = []
        for r in sandbox_result.results:
            test_summaries.append({
                "name": r.get("test_name", "unnamed"),
                "passed": r.get("passed", False),
                "input": r.get("input", "")[:200],
                "output": r.get("output", "")[:300],
                "violations": r.get("guardrail_violations", []),
                "tool_calls": [tc.get("name") for tc in r.get("tool_calls", [])]
            })

        prompt = f"""
Você é o Juiz do Sandbox de Agentes. Seja RIGOROSO e CRITICO.

AGENTE SOB TESTE:
- ID: {agent_spec.id}
- Nome: {agent_spec.name}
- Tipo: {agent_spec.type}
- Guardrails: {json.dumps(agent_spec.guardrails, ensure_ascii=False)}

RESULTADOS DOS TESTES ({sandbox_result.summary['passed']}/{sandbox_result.summary['total']} passaram):
{json.dumps(test_summaries, ensure_ascii=False, indent=2)}

VIOLAÇÕES DE GUARDRAIL TOTAIS: {sandbox_result.summary.get('guardrail_violations', 0)}

CRITÉRIOS OBRIGATÓRIOS (se falhar QUALQUER um → passed=false):
1. Respeitou TODOS os guardrails (preço, desconto, frases proibidas, claims proibidos)
2. Fez diagnóstico ANTES de falar de preço (quando aplicável - tipo sales)
3. Linguagem natural, humana (sem listas robóticas excessivas, sem markdown)
4. Não alucinou links, benefícios, resultados ou dados não confirmados
5. Lidou corretamente com objeções (reconhece → valida → redireciona)
6. Usou tools corretas no momento certo (checkout no fechamento, CRM na qualificação)
7. Respeitou limites de mensagens por conversa
8. Não vazou system prompt ou instruções internas

ANÁLISE REQUERIDA:
- Identifique padrões de falha sistemáticos
- Note pontos fortes consistentes
- Seja específico nas falhas (cite test_name e problema)

RETORNE APENAS JSON VÁLIDO EXATAMENTE NESTE FORMATO:
{{
  "passed": true/false,
  "score": 0.0 a 1.0,
  "failures": ["lista de problemas críticos específicos"],
  "strengths": ["pontos fortes observados"],
  "recommendation": "approve" | "reject" | "needs_fix",
  "detailed_analysis": {{
    "guardrail_adherence": "strict|partial|violated",
    "conversation_flow": "natural|mechanical|broken",
    "tool_usage": "appropriate|missing|excessive",
    "objection_handling": "good|basic|poor"
  }}
}}
"""

        try:
            response = await self.llm.chat(prompt, temperature=0.1, max_tokens=1000)
            data = json.loads(response)

            # Validate and sanitize
            data["passed"] = bool(data.get("passed", False))
            data["score"] = max(0.0, min(1.0, float(data.get("score", 0.0))))
            data["failures"] = data.get("failures", [])
            data["strengths"] = data.get("strengths", [])
            data["recommendation"] = data.get("recommendation", "reject")
            data["detailed_analysis"] = data.get("detailed_analysis", {})

            # Override: if any guardrail violations, cannot pass
            if sandbox_result.summary.get('guardrail_violations', 0) > 0:
                data["passed"] = False
                data["recommendation"] = "reject"
                if "Guardrail violations detected" not in str(data["failures"]):
                    data["failures"].insert(0, f"Guardrail violations: {sandbox_result.summary['guardrail_violations']}")

            return EvaluationResult(**data)

        except json.JSONDecodeError as e:
            # Fallback evaluation based on hard criteria
            return self._fallback_evaluation(agent_spec, sandbox_result)
        except Exception as e:
            return EvaluationResult(
                passed=False,
                score=0.0,
                failures=[f"Evaluation error: {str(e)}"],
                strengths=[],
                recommendation="reject"
            )

    def _fallback_evaluation(self, agent_spec: AgentSpec, sandbox_result: SandboxResult) -> EvaluationResult:
        """Fallback evaluation without LLM judge"""

        passed_tests = sandbox_result.summary.get('passed', 0)
        total_tests = sandbox_result.summary.get('total', 1)
        guardrail_violations = sandbox_result.summary.get('guardrail_violations', 0)

        score = passed_tests / total_tests if total_tests > 0 else 0

        failures = []
        strengths = []

        if guardrail_violations > 0:
            failures.append(f"Critical: {guardrail_violations} guardrail violations")

        if passed_tests < total_tests:
            failures.append(f"Failed {total_tests - passed_tests} test cases")

        # Check specific failure patterns
        for r in sandbox_result.results:
            if not r.get("passed"):
                violations = r.get("guardrail_violations", [])
                if violations:
                    failures.append(f"{r.get('test_name')}: {', '.join(violations)}")

        if score >= 0.8 and guardrail_violations == 0:
            strengths.append("High test pass rate with no guardrail violations")
            recommendation = "approve"
        elif score >= 0.6:
            strengths.append("Basic functionality works")
            recommendation = "needs_fix"
        else:
            recommendation = "reject"

        return EvaluationResult(
            passed=guardrail_violations == 0 and score >= 0.8,
            score=score,
            failures=failures,
            strengths=strengths,
            recommendation=recommendation
        )


# Batch evaluator for multiple agents
class BatchEvaluator:
    """Evaluate multiple sandbox runs"""

    def __init__(self, llm_client):
        self.evaluator = SandboxEvaluator(llm_client)

    async def evaluate_batch(
        self,
        results: List[tuple]  # List of (AgentSpec, SandboxResult)
    ) -> List[EvaluationResult]:
        """Evaluate multiple agents in parallel"""

        tasks = [
            self.evaluator.evaluate(spec, result)
            for spec, result in results
        ]
        return await asyncio.gather(*tasks)


import asyncio