import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import RESTRICTED_PARTIES, ApiError, pattern_param, run, text_param


def parties(raw: Any, label: str) -> list[dict]:
    """Owners or officers: a JSON array of objects, or one name per line (owners as `Name | 60`)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("["):
            try:
                data = json.loads(text)
            except ValueError as error:
                raise ApiError(f"{label}: not valid JSON ({error}).") from error
        else:
            data = []
            for line in text.splitlines():
                name, _, share = line.partition("|")
                if name.strip():
                    item: dict = {"name": name.strip()[:200]}
                    if share.strip():
                        try:
                            item["pct"] = float(share.strip().rstrip("%"))
                        except ValueError as error:
                            raise ApiError(f"{label}: share after | must be a number, e.g. Jane Doe | 60.") from error
                    data.append(item)
    else:
        data = raw
    if not isinstance(data, list) or not all(isinstance(x, dict) and str(x.get("name", "")).strip() for x in data):
        raise ApiError(f"{label}: give a list of objects with a name, or one name per line.")
    return data[:50]


class KybCheckTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            company = {"name": text_param(tool_parameters, "company", "Company name", minimum=2)}
            country = pattern_param(tool_parameters, "country", "Country", r"[A-Za-z]{2}", "GB")
            owners = parties(tool_parameters.get("owners"), "Owners")
            officers = parties(tool_parameters.get("officers"), "Officers")
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        if country:
            company["country"] = country.upper()
        if len(owners) + len(officers) > 50:
            yield self.create_text_message("At most 50 owners and officers per KYB check.")
            return
        body = {"company": company, "owners": owners, "officers": officers}
        yield from run(self, RESTRICTED_PARTIES, "POST", "/v1/kyb", body=body)
