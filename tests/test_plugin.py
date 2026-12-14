import ast
from pathlib import Path

import pytest
import requests
import yaml
from conftest import ROOT
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from provider.tensorust import TensorustProvider
from tools.airspace_check import AirspaceCheckTool
from tools.kyb_check import KybCheckTool
from tools.llm_model_price import LlmModelPriceTool
from tools.llm_price_changes import LlmPriceChangesTool
from tools.ownership_exposure import OwnershipExposureTool
from tools.screen_business import ScreenBusinessTool

FEED = "urp_" + "a" * 32
PRICES = "lpp_live_" + "b" * 40
UAS = "tuas_live_" + "c" * 32
KEYS = {"restricted_parties_key": FEED, "llm_prices_key": PRICES, "uas_key": UAS}
TOOLS = {
    "screen_business": "ScreenBusinessTool",
    "ownership_exposure": "OwnershipExposureTool",
    "kyb_check": "KybCheckTool",
    "llm_model_price": "LlmModelPriceTool",
    "llm_price_changes": "LlmPriceChangesTool",
    "airspace_check": "AirspaceCheckTool",
}


def run(tool_cls, params, credentials=None):
    return list(tool_cls.from_credentials(KEYS if credentials is None else credentials).invoke(params))


def texts(messages):
    return [m.message.text for m in messages if m.type.value == "text"]


def jsons(messages):
    return [m.message.json_object for m in messages if m.type.value == "json"]


# Credentials


def test_no_key_at_all_is_rejected_without_a_request(http):
    with pytest.raises(ToolProviderCredentialValidationError) as error:
        TensorustProvider()._validate_credentials({"uas_key": "  "})
    assert "at least one" in str(error.value)
    assert http.calls == []


def test_each_saved_key_is_checked_on_its_own_read_only_route(http):
    for _ in range(3):
        http.reply({"ok": True})
    TensorustProvider()._validate_credentials({k: f" {v} " for k, v in KEYS.items()})
    assert [(c["method"], c["url"]) for c in http.calls] == [
        ("GET", "https://feed.tensorust.com/v1/watchlist"),
        ("GET", "https://prices.tensorust.com/v1/me"),
        ("GET", "https://uas.tensorust.com/api/v1/me"),
    ]
    assert [c["headers"]["Authorization"] for c in http.calls] == [
        f"Bearer {FEED}",
        f"Bearer {PRICES}",
        f"Bearer {UAS}",
    ]
    assert all(c["timeout"] == 30 for c in http.calls)


def test_only_the_keys_that_are_set_are_checked(http):
    http.reply({"plan": "pro"})
    TensorustProvider()._validate_credentials({"llm_prices_key": PRICES})
    assert [c["url"] for c in http.calls] == ["https://prices.tensorust.com/v1/me"]


def test_a_rejected_key_fails_validation_and_is_not_echoed(http):
    http.reply({"error": f"unknown API key {UAS}"}, status_code=401)
    with pytest.raises(ToolProviderCredentialValidationError) as error:
        TensorustProvider()._validate_credentials({"uas_key": UAS})
    assert "UAS Pro key was not accepted" in str(error.value)
    assert UAS not in str(error.value)


def test_screening_only_feed_key_falls_back_to_an_exposure_lookup(http):
    http.reply({"error": "plan does not include this route"}, status_code=403)
    http.reply({"entities": []})
    TensorustProvider()._validate_credentials({"restricted_parties_key": FEED})
    assert http.calls[1]["url"] == "https://feed.tensorust.com/v1/exposure"
    assert http.calls[1]["params"] == {"name": "Huawei Technologies"}


def test_expired_feed_key_fails_after_the_fallback(http):
    http.reply({"error": "expired"}, status_code=403)
    http.reply({"error": "expired"}, status_code=403)
    with pytest.raises(ToolProviderCredentialValidationError):
        TensorustProvider()._validate_credentials({"restricted_parties_key": FEED})


# Tools


def test_screen_business_sends_name_country_and_date_and_returns_the_one_result(http):
    result = {"decision": "hit", "reasons": ["Name matches Huawei on 1260H."]}
    http.reply({"count": 1, "results": [result], "access": "full"})
    messages = run(ScreenBusinessTool, {"name": " Huawei Technologies ", "country": "cn", "as_of": "2026-06-30"})
    call = http.calls[0]
    assert (call["method"], call["url"]) == ("GET", "https://feed.tensorust.com/v1/screen")
    assert call["params"] == {"name": "Huawei Technologies", "country": "CN", "as_of": "2026-06-30"}
    assert call["headers"]["Authorization"] == f"Bearer {FEED}"
    assert call["timeout"] == 60
    assert jsons(messages) == [result]
    assert '"decision": "hit"' in texts(messages)[0]


@pytest.mark.parametrize(
    "params",
    [
        {"name": ""},
        {"name": "x"},
        {"name": "y" * 201},
        {"name": "Acme", "country": "CHN"},
        {"name": "Acme", "as_of": "6/30"},
    ],
)
def test_screen_business_rejects_bad_input_before_any_request(http, params):
    messages = run(ScreenBusinessTool, params)
    assert http.calls == []
    assert len(texts(messages)) == 1 and jsons(messages) == []


def test_a_tool_without_its_key_says_where_to_get_one(http):
    messages = run(ScreenBusinessTool, {"name": "Acme"}, credentials={"llm_prices_key": PRICES})
    assert http.calls == []
    assert "Restricted Parties API key" in texts(messages)[0]
    assert "https://tensorust.com/restricted-parties?channel=dify" in texts(messages)[0]


def test_ownership_exposure_by_name_or_entity_id(http):
    http.reply({"entities": []})
    http.reply({"entities": []})
    run(OwnershipExposureTool, {"name": "Huawei Technologies"})
    run(OwnershipExposureTool, {"name": "Huawei", "entity_id": "huawei"})
    assert http.calls[0]["params"] == {"name": "Huawei Technologies"}
    assert http.calls[1]["params"] == {"entity_id": "huawei"}
    assert http.calls[0]["url"] == "https://feed.tensorust.com/v1/exposure"


def test_ownership_exposure_needs_a_name_or_id(http):
    messages = run(OwnershipExposureTool, {})
    assert http.calls == [] and "business name or an entity ID" in texts(messages)[0]


def test_llm_model_price_encodes_the_path(http):
    http.reply({"model": {"provider": "openrouter", "input": 1}})
    run(LlmModelPriceTool, {"provider": "OpenRouter", "model": "meta-llama/llama-4"})
    call = http.calls[0]
    assert call["url"] == "https://prices.tensorust.com/v1/prices/openrouter/meta-llama%2Fllama-4"
    assert call["headers"]["Authorization"] == f"Bearer {PRICES}"


@pytest.mark.parametrize(
    "params", [{"provider": "openai"}, {"provider": "../x", "model": "a"}, {"provider": "openai", "model": "a b"}]
)
def test_llm_model_price_rejects_bad_ids(http, params):
    run(LlmModelPriceTool, params)
    assert http.calls == []


def test_llm_model_price_not_found_shows_the_api_message(http):
    http.reply({"error": "model not found"}, status_code=404)
    messages = run(LlmModelPriceTool, {"provider": "openai", "model": "nope"})
    assert texts(messages) == ["Tensorust error 404 (model not found)."]


def test_llm_price_changes_reads_the_newest_window_by_default(http):
    http.reply({"head": 1089, "events": []})
    http.reply({"cursor": 1079, "next_cursor": 1089, "events": [{"seq": 1089}]})
    messages = run(LlmPriceChangesTool, {"limit": 10, "provider": "OpenAI"})
    assert http.calls[0]["params"] == {"limit": 1}
    assert http.calls[1]["params"] == {"cursor": 1079, "limit": 10, "provider": "openai"}
    assert jsons(messages)[0]["events"] == [{"seq": 1089}]


def test_llm_price_changes_with_a_cursor_makes_one_request(http):
    http.reply({"events": []})
    run(LlmPriceChangesTool, {"cursor": 5})
    assert len(http.calls) == 1 and http.calls[0]["params"] == {"cursor": 5, "limit": 50}


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 1001}, {"limit": 2.5}, {"cursor": -1}, {"limit": "many"}])
def test_llm_price_changes_rejects_bad_numbers(http, params):
    run(LlmPriceChangesTool, params)
    assert http.calls == []


def test_airspace_check_single_point(http):
    http.reply({"hits": [], "sources": [], "errors": [], "checked_points": 1})
    run(AirspaceCheckTool, {"latitude": 38.8977, "longitude": -77.0365, "height_m": 60})
    call = http.calls[0]
    assert (call["method"], call["url"]) == ("POST", "https://uas.tensorust.com/api/v1/airspace/check")
    assert call["json"] == {"points": [{"lat": 38.8977, "lon": -77.0365, "height_m": 60.0}]}
    assert call["headers"]["Authorization"] == f"Bearer {UAS}"


def test_airspace_check_points_json(http):
    http.reply({"hits": []})
    run(AirspaceCheckTool, {"points": '[{"lat": 1, "lon": 2, "alt_m": 100, "extra": "dropped"}, {"lat": 3, "lon": 4}]'})
    assert http.calls[0]["json"] == {"points": [{"lat": 1.0, "lon": 2.0, "alt_m": 100.0}, {"lat": 3.0, "lon": 4.0}]}


@pytest.mark.parametrize(
    "params",
    [
        {"latitude": 95, "longitude": 0},
        {"longitude": 0},
        {"points": "not json"},
        {"points": "[]"},
        {"points": '[{"lat": 1}]'},
        {"points": "[" + ",".join(['{"lat":1,"lon":1}'] * 1001) + "]"},
    ],
)
def test_airspace_check_rejects_bad_points(http, params):
    run(AirspaceCheckTool, params)
    assert http.calls == []


# Errors


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "key was not accepted"),
        (402, "no active subscription"),
        (403, "has expired or its plan does not include"),
        (429, "rate limit or monthly quota"),
        (500, "request failed"),
    ],
)
def test_http_errors_become_safe_messages(http, status, expected):
    http.reply({"error": f"bad key {PRICES} see https://example.com/x"}, status_code=status)
    messages = run(LlmModelPriceTool, {"provider": "openai", "model": "gpt-4o"})
    text = texts(messages)[0]
    assert expected in text
    assert PRICES not in text and "https://example.com" not in text
    assert jsons(messages) == []


def test_api_message_never_carries_any_key_shape(http):
    http.reply({"error": "key lpp_live_zzzzzzzzzz rejected"}, status_code=400)
    text = texts(run(LlmModelPriceTool, {"provider": "openai", "model": "gpt-4o"}))[0]
    assert "zzzz" not in text and "lpp_live_***" in text


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (requests.Timeout(), "did not answer in time"),
        (requests.ConnectionError(), "Could not connect to uas.tensorust.com"),
    ],
)
def test_network_errors(http, error, expected):
    http.raise_error(error)
    assert expected in texts(run(AirspaceCheckTool, {"latitude": 1, "longitude": 1}))[0]


def test_non_json_answer(http):
    http.reply(None)
    assert texts(run(OwnershipExposureTool, {"name": "Acme"})) == ["Tensorust sent a response that is not JSON."]


def test_long_answers_are_cut_for_the_model_but_kept_whole_for_workflows(http):
    big = {"rows": ["x" * 100] * 500}
    http.reply(big)
    messages = run(OwnershipExposureTool, {"name": "Acme"})
    assert texts(messages)[0].endswith("(cut)")
    assert jsons(messages) == [big]


# Package shape


def test_plugin_registers_provider_and_tools():
    from dify_plugin import DifyPluginEnv
    from dify_plugin.core.plugin_registration import PluginRegistration

    registration = PluginRegistration(DifyPluginEnv())
    assert registration.get_tool_provider_cls("tensorust").__name__ == "TensorustProvider"
    for tool, class_name in TOOLS.items():
        assert registration.get_tool_cls("tensorust", tool).__name__ == class_name


def test_each_tool_file_has_one_tool_class():
    for path in Path(ROOT, "tools").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert len([n for n in tree.body if isinstance(n, ast.ClassDef)]) == 1, path.name


def test_manifest_provider_and_tools_agree():
    manifest = yaml.safe_load(Path(ROOT, "manifest.yaml").read_text(encoding="utf-8"))
    provider = yaml.safe_load(Path(ROOT, "provider/tensorust.yaml").read_text(encoding="utf-8"))
    assert manifest["version"] == manifest["meta"]["version"]
    assert manifest["network"]["domains"] == ["feed.tensorust.com", "prices.tensorust.com", "uas.tensorust.com"]
    assert manifest["author"] == provider["identity"]["author"]
    assert sorted(provider["credentials_for_provider"]) == sorted(KEYS)
    assert sorted(Path(p).stem for p in provider["tools"]) == sorted(TOOLS)
    for path in provider["tools"]:
        tool = yaml.safe_load(Path(ROOT, path).read_text(encoding="utf-8"))
        assert tool["identity"]["author"] == manifest["author"]
        assert Path(ROOT, tool["extra"]["python"]["source"]).is_file()


def test_kyb_check_posts_company_owners_and_officers(http):
    http.reply({"decision": "review", "reasons": ["owner Jane Doe: review"]})
    messages = run(KybCheckTool, {"company": " Acme Trading Ltd ", "country": "gb", "owners": "Jane Doe | 60\nNorthwind Holdings | 40%",
                                  "officers": '[{"name": "John Roe", "role": "director"}]'})
    call = http.calls[0]
    assert (call["method"], call["url"]) == ("POST", "https://feed.tensorust.com/v1/kyb")
    assert call["json"] == {"company": {"name": "Acme Trading Ltd", "country": "GB"},
                            "owners": [{"name": "Jane Doe", "pct": 60.0}, {"name": "Northwind Holdings", "pct": 40.0}],
                            "officers": [{"name": "John Roe", "role": "director"}]}
    assert jsons(messages) == [{"decision": "review", "reasons": ["owner Jane Doe: review"]}]


def test_kyb_check_rejects_bad_owner_lines_before_any_request(http):
    messages = run(KybCheckTool, {"company": "Acme Trading Ltd", "owners": "Jane Doe | sixty"})
    assert not http.calls and "number" in texts(messages)[0]
