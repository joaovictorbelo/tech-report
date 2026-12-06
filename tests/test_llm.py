import types
import unittest

from tech_report import llm


class FakeBadRequest(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message, self.status_code = message, 400


class FakeAnthropic:
    BadRequestError = FakeBadRequest
    APIStatusError = FakeBadRequest
    APIConnectionError = ConnectionError


def response():
    block = types.SimpleNamespace(type="tool_use", input={"ok": True})
    return types.SimpleNamespace(content=[block], usage=types.SimpleNamespace(input_tokens=5, output_tokens=2))


class FakeClient:
    def __init__(self, reject_forced):
        self.reject_forced, self.calls = reject_forced, []
        self.messages = types.SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.reject_forced and kwargs["tool_choice"]["type"] == "tool":
            raise FakeBadRequest('tool_choice: type "tool" is not supported for this model.')
        return response()


def make(reject_forced):
    obj = llm.AnthropicLLM.__new__(llm.AnthropicLLM)
    obj._anthropic, obj._client = FakeAnthropic, FakeClient(reject_forced)
    return obj


class StructuredTest(unittest.TestCase):
    def test_forced_tool_choice_by_default(self):
        obj = make(False)
        data, usage = obj.structured("m", "sys", "user", "t", {})
        self.assertEqual((data, usage.input_tokens), ({"ok": True}, 5))
        self.assertEqual(len(obj._client.calls), 1)

    def test_falls_back_to_auto_when_model_rejects_forced_choice(self):
        obj = make(True)
        data, _ = obj.structured("m", "sys", "user", "t", {})
        self.assertEqual(data, {"ok": True})
        first, second = obj._client.calls
        self.assertEqual(second["tool_choice"], {"type": "auto"})
        self.assertIn("chamando a ferramenta t", second["system"])

    def test_other_errors_become_llm_error_with_detail(self):
        class Boom(FakeClient):
            def create(self, **kwargs):
                raise FakeBadRequest("max_tokens inválido")

        obj = make(False)
        obj._client = Boom(False)
        with self.assertRaisesRegex(llm.LLMError, "HTTP 400 max_tokens inválido"):
            obj.structured("m", "sys", "user", "t", {})


if __name__ == "__main__":
    unittest.main()
