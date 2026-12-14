from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import LLM_PRICES, ApiError, int_param, pattern_param, request, respond, tool_key

DEFAULT_LIMIT = 50


class LlmPriceChangesTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            limit = int_param(tool_parameters, "limit", "Limit", DEFAULT_LIMIT, 1, 1000)
            cursor = int_param(tool_parameters, "cursor", "Cursor", None, 0, 10**12)
            provider = pattern_param(tool_parameters, "provider", "Provider", r"[A-Za-z0-9._\-]{1,64}", "openai")
            model = pattern_param(tool_parameters, "model", "Model", r"[A-Za-z0-9._:/@+~\-]{1,200}", "gpt-4o")
            key = tool_key(self, LLM_PRICES)
            if cursor is None:
                # No cursor: read the newest events. One small request gives the head of the log.
                head = request(LLM_PRICES, "GET", "/v1/changes", key, params={"limit": 1}).get("head")
                cursor = max(0, int(head) - limit) if isinstance(head, int) else 0
            params: dict[str, Any] = {"cursor": cursor, "limit": limit}
            if provider:
                params["provider"] = provider.lower()
            if model:
                params["model"] = model
            data = request(LLM_PRICES, "GET", "/v1/changes", key, params=params)
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        except AttributeError:
            yield self.create_text_message("Tensorust sent an unexpected response.")
            return
        yield from respond(self, data)
