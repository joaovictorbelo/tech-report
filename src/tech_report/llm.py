"""Cliente fino da API da Anthropic, com saída estruturada via tool use forçado."""

import os
from dataclasses import dataclass
from typing import Protocol


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens)


class LLM(Protocol):
    def structured(
        self, model: str, system: str, user: str, tool_name: str, schema: dict, max_tokens: int = 2000
    ) -> tuple[dict, Usage]: ...


class AnthropicLLM:
    def __init__(self, api_key: str | None = None):
        import anthropic

        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("Variável de ambiente ausente: ANTHROPIC_API_KEY")
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=key, max_retries=4)  # 429, 5xx e falhas de rede, com espera crescente

    def structured(
        self, model: str, system: str, user: str, tool_name: str, schema: dict, max_tokens: int = 2000
    ) -> tuple[dict, Usage]:
        """Pede ao modelo que responda chamando a ferramenta `tool_name`, e devolve os argumentos."""
        tools = [{"name": tool_name, "description": "Registra a resposta.", "input_schema": schema}]
        request = dict(
            model=model, max_tokens=max_tokens, system=system,
            messages=[{"role": "user", "content": user}], tools=tools,
        )
        try:
            try:
                response = self._client.messages.create(**request, tool_choice={"type": "tool", "name": tool_name})
            except self._anthropic.BadRequestError as error:
                if "tool_choice" not in str(getattr(error, "message", "")):
                    raise
                # Alguns modelos não aceitam tool_choice forçado: pede a ferramenta no prompt.
                request["system"] = f"{system}\n\nResponda chamando a ferramenta {tool_name}, sem texto adicional."
                response = self._client.messages.create(**request, tool_choice={"type": "auto"})
        except self._anthropic.APIStatusError as error:
            detail = " ".join(str(getattr(error, "message", "") or "").split())[:300]
            raise LLMError(f"API da Anthropic falhou: HTTP {error.status_code} {detail}".rstrip()) from None
        except self._anthropic.APIConnectionError:
            raise LLMError("API da Anthropic falhou: sem conexão") from None
        block = next((b for b in response.content if b.type == "tool_use"), None)
        if block is None:
            raise LLMError("a resposta do modelo veio sem a ferramenta esperada")
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        return dict(block.input), usage
