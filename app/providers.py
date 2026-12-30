"""One dispatch to a local simulation. Both adapters use the routing token estimate."""

import os
from dataclasses import dataclass
from typing import Protocol

from app.routing import Tier


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int


@dataclass(frozen=True)
class Completion:
    tier: Tier
    text: str
    usage: Usage | None


class UnbilledRejection(Exception):
    """The adapter has confirmed this dispatch incurred no charge."""


class Provider(Protocol):
    async def complete(self, tier: Tier, input_tokens: int, output_limit: int) -> Completion: ...


class CountingFake:
    def __init__(self):
        self.calls = 0

    async def complete(self, tier: Tier, input_tokens: int, output_limit: int) -> Completion:
        self.calls += 1
        return Completion(tier, "OK", Usage(input_tokens, 1))


class LiteLLMMock:
    def __init__(self):
        os.environ["LITELLM_OFFLINE_MODE"] = "true"
        import litellm

        self.sdk = litellm

    async def complete(self, tier: Tier, input_tokens: int, output_limit: int) -> Completion:
        # Supply the simulation's own usage. The SDK needs no user content.
        reply = {"role": "assistant", "content": "OK"}
        fixture = {
            "model": tier,
            "choices": [{"index": 0, "message": reply, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": input_tokens, "completion_tokens": 1,
                      "total_tokens": input_tokens + 1},
        }
        try:
            response = await self.sdk.acompletion(
                model="anthropic/" + tier,
                messages=[{"role": "user", "content": "Local simulation"}],
                max_tokens=output_limit, mock_response=fixture, num_retries=0,
                caching=False,
            )
        except self.sdk.Timeout:
            raise TimeoutError from None
        if response.model != tier:
            raise ValueError("unexpected_serving_model")
        counts = getattr(response, "usage", None)
        prompt = getattr(counts, "prompt_tokens", None)
        output = getattr(counts, "completion_tokens", None)
        usage = None
        if type(prompt) is int and prompt >= 0 and type(output) is int and 0 <= output <= output_limit:
            usage = Usage(prompt, output)
        return Completion(tier, response.choices[0].message.content, usage)
