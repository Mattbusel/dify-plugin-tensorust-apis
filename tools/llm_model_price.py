from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import LLM_PRICES, ApiError, model_path, pattern_param, run


class LlmModelPriceTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            provider = pattern_param(
                tool_parameters, "provider", "Provider", r"[A-Za-z0-9._\-]{1,64}", "openai", required=True
            )
            model = pattern_param(
                tool_parameters, "model", "Model", r"[A-Za-z0-9._:/@+~\-]{1,200}", "gpt-4o", required=True
            )
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        yield from run(self, LLM_PRICES, "GET", model_path(provider.lower(), model))
