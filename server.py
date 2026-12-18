"""Data Explorer — MCP server for Week 5.

Wraps an open country dataset and exposes it to an agent as MCP tools over STDIO.
Two tools:
    search_countries(query, limit)   -- find countries by name (worked example, hardened)
    get_country_details(name)        -- currencies, languages, borders, flag URL

Data source: the open `mledoze/countries` dataset (the data REST Countries was built
on), served as one JSON file from GitHub. No API key. It is fetched over HTTPS on the
first call and cached in memory.

Error policy: no tool raises to the client. Bad input, upstream HTTP errors, timeouts,
malformed upstream JSON and "no such country" all come back as structured
`{"error": ...}` payloads so the agent can read them and recover.

Setup:
    pip install -r requirements.txt
Run (STDIO) — register this command in your MCP client (e.g. Claude Desktop / an IDE):
    python server.py
"""
import httpx
from mcp.server.fastmcp import FastMCP

DATA_URL = "https://raw.githubusercontent.com/mledoze/countries/master/countries.json"
# Each country has a 3-letter `cca3` code; its flag lives at this URL.
FLAG_URL = "https://raw.githubusercontent.com/mledoze/countries/master/data/{cca3}.svg"

FETCH_TIMEOUT_S = 10.0   # seconds for the dataset download
MAX_INPUT_CHARS = 100    # longer input is almost certainly not a country name
MAX_LIMIT = 50           # upper bound on search results

mcp = FastMCP("data-explorer")

_countries: list[dict] | None = None  # in-memory cache of the dataset


def load_countries() -> list[dict]:
    """Download the dataset once and cache it.

    Raises httpx.HTTPError (includes timeouts) or ValueError (bad JSON / wrong shape).
    Nothing is cached on failure, so the next call retries.
    """
    global _countries
    if _countries is None:
        resp = httpx.get(DATA_URL, timeout=FETCH_TIMEOUT_S, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            raise ValueError("upstream dataset is not a JSON list")
        _countries = data
    return _countries


def _load_or_error() -> tuple[list[dict] | None, str | None]:
    """Return (countries, None) on success or (None, message) on any fetch/parse failure."""
    try:
        return load_countries(), None
    except httpx.TimeoutException:
        return None, f"upstream request timed out after {FETCH_TIMEOUT_S:.0f}s; try again"
    except httpx.HTTPError as exc:
        return None, f"upstream request failed: {exc}"
    except ValueError as exc:  # includes json.JSONDecodeError
        return None, f"upstream returned unreadable data: {exc}"


def _common(c: dict) -> str:
    return ((c.get("name") or {}).get("common")) or ""


def _official(c: dict) -> str:
    return ((c.get("name") or {}).get("official")) or ""


def _clean_input(value: str) -> tuple[str | None, str | None]:
    """Strip and validate a free-text name. Returns (cleaned, None) or (None, error)."""
    if not isinstance(value, str):
        return None, "input must be a string"
    cleaned = value.strip()
    if not cleaned:
        return None, "input must not be empty"
    if len(cleaned) > MAX_INPUT_CHARS:
        return None, f"input is too long (max {MAX_INPUT_CHARS} characters)"
    return cleaned, None


@mcp.tool()
def search_countries(query: str, limit: int = 5) -> list[dict]:
    """Search countries by name. Returns a list of {name, capital, region, subregion}.

    Matches substrings of the common or official name. No matches returns an empty list.
    `limit` is clamped to 1..50. Errors are returned as a single {"error": ...} item.
    """
    cleaned, problem = _clean_input(query)
    if problem:
        return [{"error": f"query: {problem}"}]

    countries, problem = _load_or_error()
    if problem:
        return [{"error": problem}]

    try:
        limit = max(1, min(int(limit), MAX_LIMIT))
        q = cleaned.lower()
        matches = [
            c for c in countries
            if q in _common(c).lower() or q in _official(c).lower()
        ]
        # No matches is not an error: return an empty list.
        results = []
        for c in matches[:limit]:
            results.append(
                {
                    "name": _common(c),
                    "capital": (c.get("capital") or [None])[0],
                    "region": c.get("region"),
                    "subregion": c.get("subregion"),
                }
            )
        return results
    except Exception as exc:  # last-resort guard: never crash the server
        return [{"error": f"unexpected error while searching: {exc}"}]


def _find_exact(countries: list[dict], q: str) -> dict | None:
    """Exact (case-insensitive) match on common/official name, alt spellings, or codes."""
    for c in countries:
        candidates = [_common(c), _official(c), c.get("cca2") or "", c.get("cca3") or ""]
        candidates += c.get("altSpellings") or []
        if any(str(x).lower() == q for x in candidates if x):
            return c
    return None


@mcp.tool()
def get_country_details(name: str) -> dict:
    """Get details for one country: currencies, languages, borders, and flag URL.

    `name` should be the country's name (e.g. "Germany", "Switzerland") or an ISO code
    ("DEU", "CH"); the match is exact and case-insensitive. Returns:
      {name, official_name, cca3, capital, region, subregion,
       currencies: [{code, name, symbol}], languages: [{code, name}],
       borders: [{cca3, name}], flag_url}
    If nothing matches exactly, returns {"error": ..., "suggestions": [...]} with up to
    five close names so the caller can retry. Errors never raise.
    """
    cleaned, problem = _clean_input(name)
    if problem:
        return {"error": f"name: {problem}"}

    countries, problem = _load_or_error()
    if problem:
        return {"error": problem}

    try:
        match = _find_exact(countries, cleaned.lower())
        if match is None:
            q = cleaned.lower()
            suggestions = [
                _common(c) for c in countries if q in _common(c).lower()
            ][:5]
            return {
                "error": f"no country matches '{cleaned}'",
                "suggestions": suggestions,
            }

        # Map neighbour codes to readable names (codes missing from the data get name=None).
        names_by_code = {c.get("cca3"): _common(c) for c in countries if c.get("cca3")}
        cca3 = match.get("cca3")

        currencies = [
            {"code": code, "name": info.get("name"), "symbol": info.get("symbol")}
            for code, info in (match.get("currencies") or {}).items()
        ]
        languages = [
            {"code": code, "name": lang_name}
            for code, lang_name in (match.get("languages") or {}).items()
        ]
        borders = [
            {"cca3": code, "name": names_by_code.get(code)}
            for code in (match.get("borders") or [])
        ]

        return {
            "name": _common(match),
            "official_name": _official(match),
            "cca3": cca3,
            "capital": (match.get("capital") or [None])[0],
            "region": match.get("region"),
            "subregion": match.get("subregion"),
            "currencies": currencies,
            "languages": languages,
            "borders": borders,
            "flag_url": FLAG_URL.format(cca3=cca3) if cca3 else None,
        }
    except Exception as exc:  # last-resort guard: never crash the server
        return {"error": f"unexpected error while reading details: {exc}"}


if __name__ == "__main__":
    mcp.run()
