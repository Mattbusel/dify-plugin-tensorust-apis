# Privacy policy

This plugin is published by Tensorust LLC (https://tensorust.com), which also makes and runs the APIs it calls.

## What the plugin sends

When a tool runs, the plugin sends that tool's inputs to one Tensorust API over HTTPS:

- Screen Business and Ownership Exposure: a business name, an optional country code, date or entity ID, to `https://feed.tensorust.com`.
- LLM Model Price and LLM Price Changes: a provider and model id, a limit and a cursor, to `https://prices.tensorust.com`.
- Drone Airspace Check: latitude, longitude and optional height or altitude of the points you enter, to `https://uas.tensorust.com`.

Each request carries the API key you saved for that API in its `Authorization` header. When you save keys in Dify, the plugin checks each one with a single read-only request to its own API.

The plugin sends no conversation history, user identifiers or files, and it calls no other host. Drone Airspace Check sends locations: enter planned flight points, not the location of a person.

## What the plugin stores

The plugin stores nothing. It keeps no logs, files or caches. Dify stores the API keys you enter, as it does for every plugin credential.

## What Tensorust does with the data

Tensorust uses the inputs of each request to answer it, and counts requests against the plan of the key that made them. Tensorust does not sell this data. The APIs are hosted on Vercel, which keeps standard server logs (time, path, IP address and client type). The company privacy policy is at https://tensorust.com/privacy.

## Contact

support@tensorust.com
