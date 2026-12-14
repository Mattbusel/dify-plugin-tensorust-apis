"""Calls to the Tensorust APIs and conversion of their answers to tool output.

The provider and the tools share this module. A tool file must hold only one Tool
subclass, so the shared code lives here and not in tools/.

Three Tensorust APIs, each with its own key:

- Restricted Parties (https://feed.tensorust.com): business screens and ownership exposure.
- LLM Prices Pro (https://prices.tensorust.com): model prices and the price change log.
- UAS Pro (https://uas.tensorust.com): drone airspace checks.

Every request goes to one of these fixed hosts. No input changes the host.
"""

from __future__ import annotations

import json
import re
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import requests

USER_AGENT = "tensorust-dify-plugin/0.0.1"
DEFAULT_TIMEOUT = 60
CREDENTIALS_TIMEOUT = 30
MAX_TEXT = 30000
MAX_ERROR = 300

KEY_RE = re.compile(r"\b(urp_|lpp_live_|lpp_test_|tuas_live_|tuas_test_|tdk_)[A-Za-z0-9_\-]+")


@dataclass(frozen=True)
class Product:
    label: str
    credential: str
    base_url: str
    check_path: str
    get_key_url: str


RESTRICTED_PARTIES = Product(
    label="Restricted Parties",
    credential="restricted_parties_key",
    base_url="https://feed.tensorust.com",
    check_path="/v1/watchlist",
    get_key_url="https://tensorust.com/restricted-parties?channel=dify",
)
LLM_PRICES = Product(
    label="LLM Prices Pro",
    credential="llm_prices_key",
    base_url="https://prices.tensorust.com",
    check_path="/v1/me",
    get_key_url="https://prices.tensorust.com/?channel=dify#pricing",
)
UAS = Product(
    label="UAS Pro",
    credential="uas_key",
    base_url="https://uas.tensorust.com",
    check_path="/api/v1/me",
    get_key_url="https://uas.tensorust.com/?channel=dify#pricing",
)
PRODUCTS = (RESTRICTED_PARTIES, LLM_PRICES, UAS)

# A screening-only Restricted Parties key may not open the watchlist (403). The key check
# then falls back to one read-only exposure lookup, which every plan includes.
EXPOSURE_CHECK_NAME = "Huawei Technologies"


class ApiError(Exception):
    """An error message that is safe to show to the user and to the model. It never contains a key."""


# Inputs


def clean_key(value: Any) -> str:
    """The key from the credentials, stripped, or an empty string when none is set."""
    if not isinstance(value, str):
        return ""
    return value.strip()


def tool_key(tool, product: Product) -> str:
    """The key saved for one product, or raise ApiError saying where to get one."""
    credentials = getattr(tool.runtime, "credentials", None) or {}
    key = clean_key(credentials.get(product.credential))
    if not key:
        raise ApiError(
            f"This tool needs a Tensorust {product.label} API key. Add it in the Tensorust plugin settings. "
            f"Get a key: {product.get_key_url}"
        )
    return key


def text_param(
    params: dict, name: str, label: str, required: bool = True, limit: int = 200, minimum: int = 1
) -> str | None:
    """A trimmed string parameter, checked for presence and length."""
    value = params.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(f"{label} is required.")
        return None
    value = str(value).strip()
    if len(value) < minimum:
        raise ApiError(f"{label} must be at least {minimum} characters.")
    if len(value) > limit:
        raise ApiError(f"{label} must be at most {limit} characters.")
    return value


def pattern_param(
    params: dict, name: str, label: str, pattern: str, example: str, required: bool = False
) -> str | None:
    """A trimmed string parameter that must match a pattern."""
    value = text_param(params, name, label, required=required, limit=200)
    if value is not None and not re.fullmatch(pattern, value):
        raise ApiError(f"{label} is not valid. Example: {example}.")
    return value


def int_param(params: dict, name: str, label: str, default: int | None, low: int, high: int) -> int | None:
    """An integer parameter within [low, high], or the default when it is not set."""
    value = params.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ApiError(f"{label} must be a whole number.") from None
    if number != int(number):
        raise ApiError(f"{label} must be a whole number.")
    number = int(number)
    if not low <= number <= high:
        raise ApiError(f"{label} must be between {low} and {high}.")
    return number


def float_param(params: dict, name: str, label: str, low: float, high: float, required: bool = False) -> float | None:
    """A number parameter within [low, high]."""
    value = params.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(f"{label} is required.")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ApiError(f"{label} must be a number.") from None
    if number != number or not low <= number <= high:
        raise ApiError(f"{label} must be between {low:g} and {high:g}.")
    return number


# HTTP


def _scrub(text: str, key: str) -> str:
    if key:
        text = text.replace(key, "***")
    return KEY_RE.sub(lambda m: m.group(1) + "***", text)


def _api_message(response, key: str) -> str:
    """The API's own short error message, if it sent one, without links or keys."""
    try:
        body = response.json()
    except ValueError:
        return ""
    message = body.get("error") if isinstance(body, dict) else None
    if isinstance(message, dict):
        message = message.get("message")
    if not isinstance(message, str):
        return ""
    message = re.sub(r"\s*https?://\S+", "", message).strip()
    return _scrub(message[:MAX_ERROR], key)


def request(
    product: Product,
    method: str,
    path: str,
    key: str,
    params: dict | None = None,
    body: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Any:
    """One request to a Tensorust API. Returns the parsed JSON answer or raises ApiError."""
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT, "Authorization": f"Bearer {key}"}
    host = product.base_url.split("//", 1)[1]
    try:
        response = requests.request(
            method, product.base_url + path, params=params, json=body, headers=headers, timeout=timeout
        )
    except requests.Timeout:
        raise ApiError(f"{host} did not answer in time. Try again.") from None
    except requests.RequestException:
        raise ApiError(f"Could not connect to {host}. Check the network.") from None

    status = response.status_code
    if status >= 400:
        detail = _api_message(response, key)
        suffix = f" ({detail})" if detail else ""
        if status == 401:
            raise ApiError(
                f"Tensorust error 401: the {product.label} key was not accepted. Check it in the plugin settings."
            )
        if status == 402:
            raise ApiError(
                f"Tensorust error 402: the {product.label} key has no active subscription. "
                f"Renew or upgrade: {product.get_key_url}"
            )
        if status == 403:
            raise ApiError(
                f"Tensorust error 403: the {product.label} key has expired or its plan does not include this request."
            )
        if status == 429:
            raise ApiError(f"Tensorust error 429: the {product.label} rate limit or monthly quota was reached{suffix}.")
        if status in (400, 404, 413, 422):
            raise ApiError(f"Tensorust error {status}{suffix or ': the request was not accepted'}.")
        raise ApiError(f"Tensorust error {status}: the request failed. Try again in a minute.")

    try:
        return response.json()
    except ValueError:
        raise ApiError("Tensorust sent a response that is not JSON.") from None


def check_credentials(credentials: dict) -> None:
    """At least one key must be set, and every key that is set must be accepted by its API."""
    credentials = credentials or {}
    keys = {product: clean_key(credentials.get(product.credential)) for product in PRODUCTS}
    if not any(keys.values()):
        raise ApiError(
            "Add at least one Tensorust API key: Restricted Parties, LLM Prices Pro or UAS Pro. "
            "Each tool uses the key of its own API."
        )
    for product, key in keys.items():
        if not key:
            continue
        try:
            request(product, "GET", product.check_path, key, timeout=CREDENTIALS_TIMEOUT)
        except ApiError as error:
            if product is RESTRICTED_PARTIES and "error 403" in str(error):
                request(
                    product,
                    "GET",
                    "/v1/exposure",
                    key,
                    params={"name": EXPOSURE_CHECK_NAME},
                    timeout=CREDENTIALS_TIMEOUT,
                )
                continue
            raise


# Output


def as_text(data: Any) -> str:
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n... (cut)"


def respond(tool, data: Any) -> Generator:
    """A text message for agents, then a JSON message for workflow variables."""
    yield tool.create_text_message(as_text(data))
    if isinstance(data, dict):
        yield tool.create_json_message(data)
    elif isinstance(data, list):
        yield tool.create_json_message({"results": data})
    else:
        yield tool.create_json_message({"text": str(data)})


def run(tool, product: Product, method: str, path: str, params=None, body=None, transform=None) -> Generator:
    """Call one API with the product's saved key and yield its answer, or a safe error message."""
    try:
        key = tool_key(tool, product)
        data = request(product, method, path, key, params=params, body=body)
        if transform:
            data = transform(data, key)
    except ApiError as error:
        yield tool.create_text_message(str(error))
        return
    yield from respond(tool, data)


def model_path(provider: str, model: str) -> str:
    """The price route for one model, with both path segments URL-encoded."""
    return f"/v1/prices/{quote(provider, safe='')}/{quote(model, safe='')}"
