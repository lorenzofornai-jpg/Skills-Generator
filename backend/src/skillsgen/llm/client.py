"""Provider-agnostic structured-output interface and the Anthropic implementation."""

from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        model: str,
        max_tokens: int = 4000,
        system: str | None = None,
    ) -> T: ...


class AnthropicClient:
    """Structured output with the SDK's native `messages.parse(output_format=...)`."""

    def __init__(self, api_key: str) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)

    def structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        model: str,
        max_tokens: int = 4000,
        system: str | None = None,
    ) -> T:
        response = self._client.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=system or "",
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
        )
        parsed = response.parsed_output
        if parsed is None:
            raise LLMError(f"No structured output (stop_reason={response.stop_reason})")
        return parsed
