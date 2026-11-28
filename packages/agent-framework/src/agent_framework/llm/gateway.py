# =========================================================================
# LLM Gateway - Unified LLM Access with Fallback & Caching
# =========================================================================

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, AsyncGenerator

import structlog
from pydantic import BaseModel, ConfigDict

logger = structlog.get_logger(__name__)


@dataclass
class LLMConfig:
    """LLM configuration."""
    provider: str = "anthropic"  # anthropic, openai, local
    model: str = "claude-3-5-sonnet-20241022"
    api_key: str = ""
    base_url: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2000
    timeout_seconds: int = 30
    max_retries: int = 3
    fallback_models: List[str] = field(default_factory=list)
    enable_cache: bool = True
    cache_ttl_seconds: int = 3600


@dataclass
class LLMResponse:
    """LLM response with metadata."""
    content: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = 0.0
    model: str = ""
    provider: str = ""
    latency_ms: int = 0
    cached: bool = False
    trace_id: str = ""


@dataclass
class LLMUsage:
    """LLM usage tracking."""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float


class LLMGateway:
    """Unified gateway for LLM access with caching, fallback, and observability."""

    def __init__(self, config: LLMConfig, redis=None):
        self.config = config
        self.redis = redis
        self._client = None
        self._init_client()

    def _init_client(self) -> None:
        """Initialize LLM client based on provider."""
        if self.config.provider == "anthropic":
            try:
                import anthropic
                self._client = anthropic.AsyncAnthropic(
                    api_key=self.config.api_key,
                    base_url=self.config.base_url,
                    timeout=self.config.timeout_seconds,
                )
            except ImportError:
                logger.warning("anthropic_not_installed", provider=self.config.provider)
        elif self.config.provider == "openai":
            try:
                import openai
                self._client = openai.AsyncOpenAI(
                    api_key=self.config.api_key,
                    base_url=self.config.base_url,
                    timeout=self.config.timeout_seconds,
                )
            except ImportError:
                logger.warning("openai_not_installed", provider=self.config.provider)
        else:
            logger.warning("unknown_provider", provider=self.config.provider)

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        trace_id: Optional[str] = None,
        stream: bool = False,
    ) -> LLMResponse:
        """Execute chat completion with caching and fallback."""
        trace_id = trace_id or str(uuid.uuid4())
        start_time = time.perf_counter()

        # Build cache key
        cache_key = self._build_cache_key(messages, tools, temperature, max_tokens)

        # Check cache
        if self.config.enable_cache and self.redis and not stream:
            cached = await self._get_from_cache(cache_key)
            if cached:
                cached.cached = True
                cached.trace_id = trace_id
                return cached

        # Try primary model
        response = await self._execute_with_fallback(
            messages=messages,
            tools=tools,
            temperature=temperature or self.config.temperature,
            max_tokens=max_tokens or self.config.max_tokens,
            trace_id=trace_id,
        )

        response.latency_ms = int((time.perf_counter() - start_time) * 1000)
        response.trace_id = trace_id

        # Cache successful response
        if self.config.enable_cache and self.redis and not stream and response.content:
            await self._save_to_cache(cache_key, response)

        return response

    async def _execute_with_fallback(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        max_tokens: int,
        trace_id: str,
    ) -> LLMResponse:
        """Execute with fallback models on failure."""
        models_to_try = [self.config.model] + self.config.fallback_models
        last_error = None

        for model in models_to_try:
            for attempt in range(self.config.max_retries):
                try:
                    if self.config.provider == "anthropic":
                        return await self._call_anthropic(
                            messages, tools, temperature, max_tokens, model, trace_id
                        )
                    elif self.config.provider == "openai":
                        return await self._call_openai(
                            messages, tools, temperature, max_tokens, model, trace_id
                        )
                    else:
                        raise ValueError(f"Unsupported provider: {self.config.provider}")

                except Exception as e:
                    last_error = e
                    logger.warning(
                        "llm_call_failed",
                        model=model,
                        attempt=attempt + 1,
                        error=str(e),
                        trace_id=trace_id,
                    )

                    if attempt < self.config.max_retries - 1:
                        await self._exponential_backoff(attempt)

        # All models failed
        logger.error("all_llm_models_failed", trace_id=trace_id, error=str(last_error))
        return LLMResponse(
            content="",
            error=f"All models failed: {last_error}",
            trace_id=trace_id,
        )

    async def _call_anthropic(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        max_tokens: int,
        model: str,
        trace_id: str,
    ) -> LLMResponse:
        """Call Anthropic API."""
        if not self._client:
            raise RuntimeError("Anthropic client not initialized")

        # Convert messages format
        system_prompt = ""
        user_messages = []

        for msg in messages:
            if msg["role"] == "system":
                system_prompt = msg["content"]
            else:
                user_messages.append(msg)

        # Prepare tools
        anthropic_tools = None
        if tools:
            anthropic_tools = []
            for tool in tools:
                if tool.get("type") == "function":
                    fn = tool["function"]
                    anthropic_tools.append({
                        "name": fn["name"],
                        "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters", {}),
                    })

        response = await self._client.messages.create(
            model=model,
            system=system_prompt,
            messages=user_messages,
            tools=anthropic_tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        # Extract content and tool calls
        content = ""
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content += block.text
            elif block.type == "tool_use":
                tool_calls.append({
                    "id": block.id,
                    "name": block.name,
                    "arguments": block.input,
                })

        # Calculate usage and cost
        usage = response.usage
        tokens_input = usage.input_tokens
        tokens_output = usage.output_tokens
        cost = self._calculate_cost(model, tokens_input, tokens_output)

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            cost_usd=cost,
            model=model,
            provider="anthropic",
        )

    async def _call_openai(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        max_tokens: int,
        model: str,
        trace_id: str,
    ) -> LLMResponse:
        """Call OpenAI API."""
        if not self._client:
            raise RuntimeError("OpenAI client not initialized")

        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto" if tools else None,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        choice = response.choices[0]
        content = choice.message.content or ""

        tool_calls = []
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                tool_calls.append({
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": json.loads(tc.function.arguments),
                })

        usage = response.usage
        tokens_input = usage.prompt_tokens
        tokens_output = usage.completion_tokens
        cost = self._calculate_cost(model, tokens_input, tokens_output)

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            cost_usd=cost,
            model=model,
            provider="openai",
        )

    def _build_cache_key(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: Optional[float],
        max_tokens: Optional[int],
    ) -> str:
        """Build cache key from request parameters."""
        key_data = {
            "model": self.config.model,
            "messages": messages,
            "tools": tools,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        key_str = json.dumps(key_data, sort_keys=True)
        return f"llm_cache:{hashlib.sha256(key_str.encode()).hexdigest()[:32]}"

    async def _get_from_cache(self, cache_key: str) -> Optional[LLMResponse]:
        """Get response from cache."""
        try:
            cached = await self.redis.get(cache_key)
            if cached:
                data = json.loads(cached)
                return LLMResponse(**data)
        except Exception as e:
            logger.warning("cache_get_failed", error=str(e))
        return None

    async def _save_to_cache(self, cache_key: str, response: LLMResponse) -> None:
        """Save response to cache."""
        try:
            data = {
                "content": response.content,
                "tool_calls": response.tool_calls,
                "tokens_input": response.tokens_input,
                "tokens_output": response.tokens_output,
                "cost_usd": response.cost_usd,
                "model": response.model,
                "provider": response.provider,
            }
            await self.redis.setex(
                cache_key,
                self.config.cache_ttl_seconds,
                json.dumps(data)
            )
        except Exception as e:
            logger.warning("cache_set_failed", error=str(e))

    def _calculate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate cost based on model and token usage."""
        # Pricing per 1M tokens (approximate, update as needed)
        pricing = {
            "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
            "claude-3-5-haiku-20241022": {"input": 0.25, "output": 1.25},
            "claude-3-opus-20240229": {"input": 15.00, "output": 75.00},
            "gpt-4o": {"input": 5.00, "output": 15.00},
            "gpt-4o-mini": {"input": 0.15, "output": 0.60},
            "gpt-4-turbo": {"input": 10.00, "output": 30.00},
        }

        model_pricing = pricing.get(model, {"input": 5.00, "output": 15.00})

        input_cost = (input_tokens / 1_000_000) * model_pricing["input"]
        output_cost = (output_tokens / 1_000_000) * model_pricing["output"]

        return round(input_cost + output_cost, 6)

    async def _exponential_backoff(self, attempt: int) -> None:
        """Exponential backoff between retries."""
        import asyncio
        delay = min(2 ** attempt, 30)  # Max 30 seconds
        await asyncio.sleep(delay)

    async def get_embeddings(
        self,
        texts: List[str],
        model: str = "text-embedding-3-large",
    ) -> List[List[float]]:
        """Get embeddings for texts."""
        if self.config.provider != "openai":
            raise ValueError("Embeddings only supported with OpenAI provider")

        if not self._client:
            raise RuntimeError("OpenAI client not initialized")

        response = await self._client.embeddings.create(
            model=model,
            input=texts,
        )

        return [item.embedding for item in response.data]