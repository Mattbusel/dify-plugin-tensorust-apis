import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tensorust_api import UAS, ApiError, float_param, run

MAX_POINTS = 1000
MAX_POINTS_TEXT = 200000


def _number(point: dict, field: str, label: str, low: float, high: float) -> float | None:
    return float_param(point, field, f"Point {label}", low, high, required=field in ("lat", "lon"))


def parse_points(text: str) -> list[dict]:
    """A JSON array of {lat, lon, alt_m?, height_m?} objects, checked point by point."""
    if len(text) > MAX_POINTS_TEXT:
        raise ApiError("Points is too long.")
    try:
        raw = json.loads(text)
    except ValueError:
        raise ApiError('Points must be a JSON array, e.g. [{"lat": 38.89, "lon": -77.03, "height_m": 60}].') from None
    if not isinstance(raw, list) or not raw:
        raise ApiError("Points must be a non-empty JSON array.")
    if len(raw) > MAX_POINTS:
        raise ApiError(f"Send at most {MAX_POINTS} points per call.")
    points = []
    for item in raw:
        if not isinstance(item, dict):
            raise ApiError("Each point must be an object with lat and lon.")
        point = {"lat": _number(item, "lat", "lat", -90, 90), "lon": _number(item, "lon", "lon", -180, 180)}
        for field in ("alt_m", "height_m"):
            value = _number(item, field, field, -500, 20000)
            if value is not None:
                point[field] = value
        points.append(point)
    return points


class AirspaceCheckTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            points_text = tool_parameters.get("points")
            if isinstance(points_text, str) and points_text.strip():
                points = parse_points(points_text.strip())
            else:
                point = {
                    "lat": float_param(tool_parameters, "latitude", "Latitude", -90, 90, required=True),
                    "lon": float_param(tool_parameters, "longitude", "Longitude", -180, 180, required=True),
                }
                height = float_param(tool_parameters, "height_m", "Height above ground", -500, 20000)
                altitude = float_param(tool_parameters, "alt_m", "Altitude MSL", -500, 20000)
                if height is not None:
                    point["height_m"] = height
                if altitude is not None:
                    point["alt_m"] = altitude
                points = [point]
        except ApiError as error:
            yield self.create_text_message(str(error))
            return
        yield from run(self, UAS, "POST", "/api/v1/airspace/check", body={"points": points})
