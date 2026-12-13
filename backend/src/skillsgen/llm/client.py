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
        # A structured answer cut by max_tokens is invalid JSON: retry once with twice the budget.
        from pydantic import ValidationError

        budget = max_tokens
        for attempt in range(2):
            try:
                response = self._client.messages.parse(
                    model=model,
                    max_tokens=budget,
                    system=system or "",
                    messages=[{"role": "user", "content": prompt}],
                    output_format=schema,
                )
            except ValidationError as exc:
                if attempt == 0:
                    budget *= 2
                    continue
                raise LLMError(f"Invalid structured output after retry: {exc}") from exc
            parsed = response.parsed_output
            if parsed is not None:
                return parsed
            if attempt == 0 and response.stop_reason == "max_tokens":
                budget *= 2
                continue
            raise LLMError(f"No structured output (stop_reason={response.stop_reason})")
        raise LLMError("No structured output")
