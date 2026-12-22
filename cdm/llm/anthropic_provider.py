"""Layer 1: Claude (Anthropic) Foundation Model Provider.

Calls the Messages API through the official `anthropic` SDK. When a schema is given, the answer is constrained to it
with structured outputs, so it is valid JSON for that schema. The SDK retries rate limits and server errors itself;
a refusal or an answer cut off at the output limit is an error, never a partial answer.

The key comes from the environment (ANTHROPIC_API_KEY) or the config, never from code.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel

from cdm.llm.base import BaseLLMProvider, LLMMessage, LLMProviderConfig

logger = logging.getLogger("cdm.llm.anthropic")

DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept the server-side refusal fallback; on a decline the API reruns the request on another model.
# From Anthropic's "Fallback models" reference, read 2026-12-22 (Haiku 5.5 has none).
_FALLBACK_MODELS = ("claude-opus-5-6", "claude-opus-5-5", "claude-sonnet-5-6", "claude-sonnet-5-5")


def _has_open_object(node: Any) -> bool:
    """Whether a JSON schema has an object that takes keys it does not list (a free-form dict)."""
    if isinstance(node, dict):
        if node.get("type") == "object" and (node.get("additionalProperties") not in (None, False)
                                             or not node.get("properties")):
            return True
        return any(_has_open_object(v) for v in node.values())
    if isinstance(node, list):
        return any(_has_open_object(v) for v in node)
    return False


class AnthropicProvider(BaseLLMProvider):
    """Claude through the Messages API, with schema-constrained output and a server-side refusal fallback."""

    LABEL = "Claude"

    def __init__(self, config: Optional[LLMProviderConfig] = None, client: Any = None):
        super().__init__(config=config)
        env_timeout = os.environ.get("CDM_LLM_TIMEOUT")
        self.timeout_seconds = float(env_timeout) if env_timeout else self.config.timeout_seconds
        effort = os.environ.get("CDM_LLM_REASONING_EFFORT", "").strip().lower()
        if effort and effort not in EFFORTS:
            raise ValueError(f"CDM_LLM_REASONING_EFFORT for Claude must be one of: {', '.join(EFFORTS)}.")
        self.effort = effort or None
        if client is None:
            import anthropic

            # No key given: the SDK reads ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or an `ant auth login` profile
            client = anthropic.Anthropic(
                api_key=self.config.api_key or None,
                timeout=self.timeout_seconds,
                max_retries=self.config.max_retries,
            )
        self.client = client

    def _call_model(self, messages: List[LLMMessage], temperature: float) -> Tuple[str, int, int]:
        return self._send(messages, None)

    def _call_structured(self, messages, temperature, schema) -> Tuple[str, int, int]:
        # Structured outputs closes every object, so a free-form one (the agent's tool arguments) could only ever be
        # {}: such schemas are asked for in the prompt and checked (and repaired once) by the validator instead
        if isinstance(schema, type) and issubclass(schema, BaseModel) and not _has_open_object(
                schema.model_json_schema()):
            from anthropic import BadRequestError, transform_schema

            try:
                return self._send(messages, transform_schema(schema), raise_bad_request=True)
            except BadRequestError as err:
                logger.info(f"{self.LABEL} refused the output schema ({err.message}); asking without it.")
        return self._send(messages, None)

    def _send(self, messages: List[LLMMessage], json_schema: Optional[Dict[str, Any]],
              raise_bad_request: bool = False) -> Tuple[str, int, int]:
        import anthropic

        # Claude takes the system prompt apart from the turns; temperature is not sent (current models refuse it)
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role in ("user", "assistant")]
        if not turns:
            turns = [{"role": "user", "content": system}]
            system = ""
        params: Dict[str, Any] = {"model": self.config.model_name, "max_tokens": self.config.max_output_tokens,
                                  "messages": turns}
        if system:
            params["system"] = system
        output_config: Dict[str, Any] = {}
        if self.effort:
            output_config["effort"] = self.effort
        if json_schema:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        if output_config:
            params["output_config"] = output_config

        try:
            if self.config.model_name in _FALLBACK_MODELS:
                resp = self.client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **params)
            else:
                resp = self.client.messages.create(**params)
        except anthropic.APITimeoutError as err:
            raise RuntimeError(f"{self.LABEL} gave no answer within {self.timeout_seconds:.0f}s.") from err
        except anthropic.BadRequestError as err:
            if raise_bad_request:
                raise
            raise RuntimeError(f"{self.LABEL} rejected the request: HTTP 400: {err.message}") from err
        except anthropic.RateLimitError as err:
            raise RuntimeError(f"{self.LABEL} rate limit still reached after retries: {err.message}") from err
        except anthropic.APIStatusError as err:
            raise RuntimeError(f"{self.LABEL} rejected the request: HTTP {err.status_code}: {err.message}") from err
        except anthropic.APIConnectionError as err:
            raise RuntimeError(f"{self.LABEL} API could not be reached: {err}") from err

        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            category = getattr(details, "category", None) if details else None
            raise RuntimeError(f"{self.LABEL} model refused to answer (category: {category}).")
        if resp.stop_reason == "max_tokens":
            raise RuntimeError(f"{self.LABEL} answer was cut off at the output limit.")
        raw_text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        usage = resp.usage
        in_tok = (usage.input_tokens or 0) + (getattr(usage, "cache_read_input_tokens", 0) or 0) + (
            getattr(usage, "cache_creation_input_tokens", 0) or 0)
        out_tok = usage.output_tokens or len(raw_text) // 4
        if not in_tok:
            in_tok = len(json.dumps(params)) // 4
        return raw_text, in_tok, out_tok
