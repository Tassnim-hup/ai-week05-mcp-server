# Data Explorer — MCP Server (Week 5)

Student: Tassnim ghellab — ID 2309115423

A `FastMCP` server (STDIO transport) over the open, no-key
[mledoze/countries](https://github.com/mledoze/countries) dataset. It exposes two tools:
`search_countries` and `get_country_details`.

> REST Countries' free v3.1 API was retired in October 2026 and its replacement needs an
> API key, so the server fetches the dataset directly from GitHub. That is still an HTTPS
> call with real failure modes (timeouts, HTTP errors), which the tools handle.

## Install
```bash
cd starter
python -m venv ~/venvs/week05   # keep the venv outside the repo folder
source ~/venvs/week05/bin/activate
pip install -r requirements.txt  # mcp<2, httpx
pip install pytest               # only to run the tests
```

## Run
```bash
python server.py
```
This speaks MCP over STDIO. It prints nothing and waits for a client on stdin; that is
normal. A client starts it for you.

## Test
```bash
python -m pytest -q             # 18 tests; the live ones need network access
python client_demo.py           # starts server.py over stdio, calls both tools, writes transcript.txt
```

## Register in an MCP client

Claude Desktop reads its MCP servers from `claude_desktop_config.json`
(Settings > Developer > Edit Config). Add an entry, using the absolute path to the Python
interpreter in your venv and the absolute path to `server.py`:

```json
{
  "mcpServers": {
    "data-explorer": {
      "command": "/absolute/path/to/week4-work/venvs/week05/bin/python",
      "args": ["/absolute/path/to/week4-work/submissions/week05-mcp-server/starter/server.py"]
    }
  }
}
```

Restart Claude Desktop after editing the file.

**Status:** The server is registered in Claude Desktop's config under `mcpServers`
as `data-explorer`, using the absolute paths above (a backup of the previous config was
kept next to it). It was also driven end to end from the official `mcp` Python SDK
client (`client_demo.py`, output in `transcript.txt`). I did not open Claude Desktop to
confirm the tools appear in its UI, so restart the app and check the tools list.

## Tool reference

All tools return structured data. Failures never raise: they come back as an object with
an `error` key. Note that the MCP SDK sends a returned list as one content block per item,
so `search_countries` results arrive as several JSON objects.

### `search_countries(query: str, limit: int = 5)`
Finds countries whose common or official name contains `query` (case-insensitive).
- `query`: text to search for. Required, non-empty, at most 100 characters.
- `limit`: maximum results, clamped to 1..50.
- Returns a list of `{name, capital, region, subregion}`. No matches gives `[]`.
- Bad input gives `[{"error": "query: input must not be empty"}]`.

Example input: `{"query": "switz"}`
Example output (from `transcript.txt`):
```json
{"name": "Switzerland", "capital": "Bern", "region": "Europe", "subregion": "Western Europe"}
```

### `get_country_details(name: str)`
Returns details for one country. Matching is exact and case-insensitive, and accepts the
common name, official name, alternative spellings, or the 2- or 3-letter ISO code.
- `name`: required, non-empty, at most 100 characters.
- Returns `{name, official_name, cca3, capital, region, subregion, currencies, languages, borders, flag_url}`
  - `currencies`: list of `{code, name, symbol}`
  - `languages`: list of `{code, name}`
  - `borders`: list of `{cca3, name}`; `name` is `null` if the code is not in the dataset
  - `flag_url`: SVG flag URL, built from `cca3`
- No exact match gives `{"error": "no country matches '...'", "suggestions": [...]}`, where
  `suggestions` holds up to five names that contain the input.
- Bad input gives `{"error": "name: input must not be empty"}`.

Example input: `{"name": "DEU"}`
Example output (abridged from `transcript.txt`):
```json
{
  "name": "Germany",
  "official_name": "Federal Republic of Germany",
  "cca3": "DEU",
  "capital": "Berlin",
  "currencies": [{"code": "EUR", "name": "Euro", "symbol": "€"}],
  "languages": [{"code": "deu", "name": "German"}],
  "borders": [{"cca3": "AUT", "name": "Austria"}, "..."],
  "flag_url": "https://raw.githubusercontent.com/mledoze/countries/master/data/DEU.svg"
}
```

Example no-result output (`{"name": "Atlantis"}`):
```json
{"error": "no country matches 'Atlantis'", "suggestions": []}
```

## Error handling

| Situation | Result |
|---|---|
| Empty or whitespace input | `error` payload (`"input must not be empty"`) |
| Input over 100 characters | `error` payload |
| Upstream HTTP error (4xx/5xx) | `error` payload, `upstream request failed: ...` |
| Timeout (fetch limit 10 s) | `error` payload, `upstream request timed out ...` |
| Connection failure | `error` payload, `upstream request failed: ...` |
| Malformed JSON or unexpected shape | `error` payload, `upstream returned unreadable data` or `not a JSON list` |
| No matching country | `error` payload with `suggestions` (details), or `[]` (search) |
| Unexpected exception inside a tool | `error` payload; the server keeps running |

The dataset is cached only after a successful download, so a failed fetch is retried on the
next call.
