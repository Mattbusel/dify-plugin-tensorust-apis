from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import RESTRICTED_PARTIES, ApiError, pattern_param, run, text_param


class OwnershipExposureTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            name = text_param(tool_parameters, "name", "Business name", required=False, minimum=2)
            entity_id = pattern_param(tool_parameters, "entity_id", "Entity ID", r"[A-Za-z0-9._:\-]{1,120}", "huawei")
            if not name and not entity_id:
                raise ApiError("Enter a business name or an entity ID from a screen.")
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        params = {"entity_id": entity_id} if entity_id else {"name": name}
        yield from run(self, RESTRICTED_PARTIES, "GET", "/v1/exposure", params=params)
