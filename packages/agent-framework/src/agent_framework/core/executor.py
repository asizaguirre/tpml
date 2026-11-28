# =========================================================================
# Agent Executor
# =========================================================================

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Callable, Awaitable

import structlog

from .base import AgentConfig, AgentState, AgentType, ExecutionType
from ..llm.gateway import LLMGateway, LLMConfig, LLMResponse
from ..tools.registry import ToolRegistry
from ..guardrails.engine import GuardrailsEngine
from ..context.store import ContextStore

logger = structlog.get_logger(__name__)


@dataclass
class ExecutionContext:
    """Context for agent execution."""
    agent_config: AgentConfig
    context_version: str
    input_data: Dict[str, Any]
    execution_type: ExecutionType
    trigger: str
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    parent_trace_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class AgentExecutor:
    """Executes agents with full observability and guardrails."""

    def __init__(
        self,
        llm_gateway: LLMGateway,
        tool_registry: ToolRegistry,
        guardrails_engine: GuardrailsEngine,
        context_store: ContextStore,
        pool=None,
    ):
        self.llm_gateway = llm_gateway
        self.tool_registry = tool_registry
        self.guardrails_engine = guardrails_engine
        self.context_store = context_store
        self.pool = pool

    async def execute(
        self,
        agent_config: AgentConfig,
        context_version: str,
        input_data: Dict[str, Any],
        execution_type: ExecutionType = ExecutionType.REACTIVE,
        trigger: str = "manual",
    ) -> AgentState:
        """Execute an agent with full lifecycle management."""
        trace_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)
        start_time = time.perf_counter()

        # Create execution state
        state = AgentState(
            agent_id=agent_config.id,
            execution_id=trace_id,
            context_version=context_version,
            input_data=input_data,
        )

        try:
            # 1. Load context
            context = await self.context_store.get(context_version)
            if not context:
                raise ValueError(f"Context version {context_version} not found")

            # 2. Validate input
            if not await self._validate_input(agent_config, input_data):
                raise ValueError("Input validation failed")

            # 3. Check guardrails pre-execution
            guardrail_result = await self.guardrails_engine.check_pre_execution(
                agent_config, input_data, context
            )
            if not guardrail_result.allowed:
                state.success = False
                state.error_message = f"Guardrail violation: {guardrail_result.violations}"
                await self._persist_execution(state, execution_type, trigger)
                return state

            # 4. Build system prompt with context
            system_prompt = self._build_system_prompt(agent_config, context, input_data)

            # 5. Prepare tools
            available_tools = self.tool_registry.get_tools(agent_config.tools)
            tool_schemas = [tool.get_schema() for tool in available_tools.values()]

            # 6. Execute LLM call with tool support
            llm_response = await self._execute_llm_loop(
                system_prompt=system_prompt,
                user_input=input_data.get("message", ""),
                tools=available_tools,
                tool_schemas=tool_schemas,
                max_iterations=5,
                trace_id=trace_id,
            )

            # 7. Update state with results
            state.output_data = llm_response.output
            state.tools_called = llm_response.tools_called
            state.tokens_input = llm_response.tokens_input
            state.tokens_output = llm_response.tokens_output
            state.cost_usd = llm_response.cost_usd
            state.success = True

            # 8. Check guardrails post-execution
            post_result = await self.guardrails_engine.check_post_execution(
                agent_config, state.output_data, context
            )
            if not post_result.allowed:
                state.success = False
                state.error_message = f"Post-execution guardrail violation: {post_result.violations}"

        except Exception as e:
            logger.error("agent_execution_failed",
                        agent_id=agent_config.id,
                        trace_id=trace_id,
                        error=str(e))
            state.success = False
            state.error_message = str(e)

        finally:
            # Calculate latency
            state.latency_ms = int((time.perf_counter() - start_time) * 1000)
            state.completed_at = datetime.now(timezone.utc)

            # Persist execution record
            await self._persist_execution(state, execution_type, trigger)

        return state

    async def _validate_input(self, config: AgentConfig, input_data: Dict[str, Any]) -> bool:
        """Validate input data."""
        # Basic validation - can be extended per agent type
        required_fields = config.metadata.get("required_input_fields", [])
        for field in required_fields:
            if field not in input_data:
                logger.warning("missing_required_field", field=field, agent_id=config.id)
                return False
        return True

    def _build_system_prompt(
        self,
        config: AgentConfig,
        context: Dict[str, Any],
        input_data: Dict[str, Any]
    ) -> str:
        """Build system prompt with context interpolation."""
        prompt = config.system_prompt

        # Interpolate context variables
        context_vars = {
            "context_version": context.get("version", "unknown"),
            "active_offers": context.get("catalog", {}),
            "pricing_rules": context.get("pricing", {}),
            "scripts": context.get("scripts", {}),
            "creative_angles": context.get("creative_angles", {}),
            "payment_rules": context.get("payment_rules", {}),
            "campaign_params": context.get("campaign_params", {}),
            "guardrails": context.get("guardrails", {}),
        }

        for key, value in context_vars.items():
            placeholder = f"{{{{{key}}}}}"
            if placeholder in prompt:
                prompt = prompt.replace(placeholder, str(value))

        return prompt

    async def _execute_llm_loop(
        self,
        system_prompt: str,
        user_input: str,
        tools: Dict[str, Any],
        tool_schemas: List[Dict[str, Any]],
        max_iterations: int,
        trace_id: str,
    ) -> LLMResponse:
        """Execute LLM with tool calling loop."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]

        total_tokens_input = 0
        total_tokens_output = 0
        total_cost = 0.0
        all_tools_called = []
        final_output = ""

        for iteration in range(max_iterations):
            response = await self.llm_gateway.chat_completion(
                messages=messages,
                tools=tool_schemas if iteration < max_iterations - 1 else None,
                trace_id=f"{trace_id}_iter_{iteration}",
            )

            total_tokens_input += response.tokens_input
            total_tokens_output += response.tokens_output
            total_cost += response.cost_usd

            if response.tool_calls:
                # Execute tools
                for tool_call in response.tool_calls:
                    tool_name = tool_call["name"]
                    tool_args = tool_call["arguments"]

                    if tool_name in tools:
                        tool = tools[tool_name]
                        result = await tool.execute(tool_args)
                        all_tools_called.append({
                            "name": tool_name,
                            "arguments": tool_args,
                            "result": result.model_dump() if hasattr(result, 'model_dump') else result,
                        })

                        # Add tool result to messages
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call["id"],
                            "content": str(result),
                        })
                    else:
                        logger.warning("unknown_tool", tool_name=tool_name, trace_id=trace_id)

                # Continue loop for tool results
                continue

            # No tool calls, we have final response
            final_output = response.content
            break

        return LLMResponse(
            content=final_output,
            tools_called=all_tools_called,
            tokens_input=total_tokens_input,
            tokens_output=total_tokens_output,
            cost_usd=total_cost,
        )

    async def _persist_execution(
        self,
        state: AgentState,
        execution_type: ExecutionType,
        trigger: str
    ) -> None:
        """Persist execution record to database."""
        if not self.pool:
            return

        import json

        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    INSERT INTO agent_executions (
                        id, agent_id, agent_version, execution_type, trigger,
                        input, output, tools_called, latency_ms,
                        tokens_input, tokens_output, cost_usd,
                        success, error_message, context_version, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    state.execution_id,
                    state.agent_id,
                    state.input_data.get("agent_version", "unknown"),
                    execution_type.value,
                    trigger,
                    json.dumps(state.input_data),
                    json.dumps(state.output_data),
                    json.dumps(state.tools_called),
                    state.latency_ms,
                    state.tokens_input,
                    state.tokens_output,
                    state.cost_usd,
                    state.success,
                    state.error_message,
                    state.context_version,
                    state.started_at,
                ))