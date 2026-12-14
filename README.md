# Tensorust

**Author:** tensorust
**Version:** 0.0.1
**Type:** tool
**Source:** https://github.com/Mattbusel/dify-plugin-tensorust-apis

Five read-only tools on three paid Tensorust APIs. Tensorust LLC makes and runs these APIs and maintains this plugin.

| Tool | API | What it answers |
|---|---|---|
| Screen Business | Restricted Parties | Is this business on DoD 1260H, Section 889, the FCC Covered List, UFLPA, BIOSECURE or OFAC lists, or covered through an owner? Hit, review or clear, with reasons, listing dates and rule citations. Optional country and point-in-time date. |
| Ownership Exposure | Restricted Parties | Is the business covered under the OFAC 50 Percent Rule or the BIS Affiliates Rule through known ownership chains? Aggregate share, each owner, the path, and the companies under it. |
| LLM Model Price | LLM Prices Pro | The current API price of one model (input, output, cache, batch and other tiers per 1M tokens) and its context length, modalities and parameters. |
| LLM Price Changes | LLM Prices Pro | The latest price change events (added, changed, removed), for all models or one provider or model. |
| Drone Airspace Check | UAS Pro | FAA airspace, prohibited and restricted areas, UAS facility map ceilings, stadiums and current TFRs for one point or up to 1000 flight points. |

Screens and ownership answers are evidence for review, not legal determinations. The airspace check does not replace FAA authorization (LAANC or DroneZone).

## Setup

1. Install the plugin from the Dify Marketplace.
2. Open **Tools > Tensorust > Authorize** and paste the key of each API you use. Every key is optional, but at least one is needed. A tool whose key is missing answers with a link to get one.
   - **Restricted Parties API key** (`urp_...`): https://tensorust.com/restricted-parties?channel=dify
   - **LLM Prices Pro API key** (`lpp_live_...`): https://prices.tensorust.com/checkout?plan=pro&interval=month&channel=dify
   - **UAS Pro API key** (`tuas_live_...`): https://uas.tensorust.com/api/checkout?plan=pro&channel=dify
3. On save, the plugin checks each key with one read-only request to its own API (`GET /v1/watchlist`, `GET /v1/me` or `GET /api/v1/me`) and rejects a key that is not accepted.

## Usage

Add the tools to an agent, or use them as nodes in a chatflow or workflow. Each tool returns a text message (for agents) and a JSON message (for workflow variables).

- **Screen Business:** `name` (required, e.g. Huawei Technologies), `country` (optional, e.g. CN), `as_of` (optional, YYYY-MM-DD).
- **Ownership Exposure:** `name`, or `entity_id` from a screen.
- **LLM Model Price:** `provider` (e.g. openai, anthropic, google, mistral, bedrock, openrouter) and `model` (e.g. gpt-4o).
- **LLM Price Changes:** `limit` (1 to 1000, default 50), optional `provider` and `model`, optional `cursor` (the `next_cursor` of an earlier answer) to read only newer events.
- **Drone Airspace Check:** `latitude` and `longitude` with optional `height_m` (above ground) or `alt_m` (above mean sea level), or `points`, a JSON array such as `[{"lat": 38.89, "lon": -77.03, "height_m": 60}]`.

Example agent prompts:

- "Screen Hikvision and tell me which rules apply to a federal grant purchase."
- "What does claude-sonnet-4-6 cost per million output tokens, and what changed in OpenAI pricing lately?"
- "Can I fly a drone at 60 m over 38.8977, -77.0365?"

## Connection requirements

The plugin calls three fixed HTTPS hosts, declared in `manifest.yaml`: `feed.tensorust.com`, `prices.tensorust.com` and `uas.tensorust.com`. No input changes the host. Requests time out after 60 seconds (30 seconds for the key check). The keys are sent only in the `Authorization` header of their own API and never appear in tool output or error messages.

## Privacy

See [PRIVACY.md](PRIVACY.md).

## Support

support@tensorust.com, or open an issue at https://github.com/Mattbusel/dify-plugin-tensorust-apis/issues.
