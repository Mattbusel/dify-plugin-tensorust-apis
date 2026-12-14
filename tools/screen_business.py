from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import RESTRICTED_PARTIES, ApiError, pattern_param, run, text_param


def first_result(data: Any, key: str) -> Any:
    """The API screens up to 25 names per call; this tool sends one, so return that one result."""
    if isinstance(data, dict):
        results = data.get("results")
        if isinstance(results, list) and len(results) == 1 and isinstance(results[0], dict):
            return results[0]
    return data


class ScreenBusinessTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            params = {"name": text_param(tool_parameters, "name", "Business name", minimum=2)}
            country = pattern_param(tool_parameters, "country", "Country", r"[A-Za-z]{2}", "CN")
            as_of = pattern_param(tool_parameters, "as_of", "Date", r"\d{4}-\d{2}-\d{2}", "2026-06-30")
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        if country:
            params["country"] = country.upper()
        if as_of:
            params["as_of"] = as_of
        yield from run(self, RESTRICTED_PARTIES, "GET", "/v1/screen", params=params, transform=first_result)
