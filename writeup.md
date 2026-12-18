Student: Tassnim ghellab — ID 2309115423

# Week 5 Writeup — Data Explorer MCP Server

## What was built
- `server.py`: two tools over the mledoze/countries dataset (STDIO, FastMCP).
  - `search_countries(query, limit)` (worked example, hardened: input cleaning, `limit` clamped to 1..50, unexpected-error guard).
  - `get_country_details(name)` (new): returns currencies, languages, borders (with neighbour names), capital/region, and the flag URL built from `cca3`. Exact, case-insensitive match on name, alt spellings, or ISO code; on no exact match it returns up to five suggestions.
- `test_server.py`: 18 pytest tests (good input, bad input, HTTP 500, timeout, connection error, bad JSON, wrong shape, no-match, live dataset). All 18 passed.
- `client_demo.py`: official `mcp` SDK client that spawns `python server.py` over stdio and saves `transcript.txt`.
- `README.md`: install, run, Claude Desktop config snippet (NOT registered by me), and the tool reference.

## How errors are handled
- No tool raises to the client. Every failure returns a structured object (`{"error": ...}`, or `[{"error": ...}]` for the list tool), so the agent can read it and recover.
- Empty/whitespace input and input over 100 characters are rejected before any network call.
- Fetch failures are separated by cause: timeouts (10 s limit), HTTP status errors, connection errors, malformed JSON, and a non-list payload each get their own message.
- A failed download is not cached, so the next call retries.
- "No match" is a normal result: search returns `[]`, details returns an error with suggestions.
- A last-resort `except Exception` in each tool keeps the server alive if something unexpected happens.

## Transcript (from transcript.txt, produced by client_demo.py)

== tools/list ==
- search_countries: Search countries by name. Returns a list of {name, capital, region, subregion}.
- get_country_details: Get details for one country: currencies, languages, borders, and flag URL.

== tools/call search_countries {"query": "switz"} ==
isError=False
{
  "name": "Switzerland",
  "capital": "Bern",
  "region": "Europe",
  "subregion": "Western Europe"
}

== tools/call search_countries {"query": "   "} ==
isError=False
{
  "error": "query: input must not be empty"
}

== tools/call get_country_details {"name": "Germany"} ==
isError=False
{
  "name": "Germany",
  "official_name": "Federal Republic of Germany",
  "cca3": "DEU",
  "capital": "Berlin",
  "region": "Europe",
  "subregion": "Western Europe",
  "currencies": [
    {
      "code": "EUR",
      "name": "Euro",
      "symbol": "€"
    }
  ],
  "languages": [
    {
      "code": "deu",
      "name": "German"
    }
  ],
  "borders": [
    {
      "cca3": "AUT",
      "name": "Austria"
    },
    {
      "cca3": "BEL",
      "name": "Belgium"
    },
    {
      "cca3": "CZE",
      "name": "Czechia"
    },
    {
      "cca3": "DNK",
      "name": "Denmark"
    },
    {
      "cca3": "FRA",
      "name": "France"
    },
    {
      "cca3": "LUX",
      "name": "Luxembourg"
    },
    {
      "cca3": "NLD",
      "name": "Netherlands"
    },
    {
      "cca3": "POL",
      "name": "Poland"
    },
    {
      "cca3": "CHE",
      "name": "Switzerland"
    }
  ],
  "flag_url": "https://raw.githubusercontent.com/mledoze/countries/master/data/DEU.svg"
}

== tools/call get_country_details {"name": "DEU"} ==
isError=False
{
  "name": "Germany",
  "official_name": "Federal Republic of Germany",
  "cca3": "DEU",
  "capital": "Berlin",
  "region": "Europe",
  "subregion": "Western Europe",
  "currencies": [
    {
      "code": "EUR",
      "name": "Euro",
      "symbol": "€"
    }
  ],
  "languages": [
    {
      "code": "deu",
      "name": "German"
    }
  ],
  "borders": [
    {
      "cca3": "AUT",
      "name": "Austria"
    },
    {
      "cca3": "BEL",
      "name": "Belgium"
    },
    {
      "cca3": "CZE",
      "name": "Czechia"
    },
    {
      "cca3": "DNK",
      "name": "Denmark"
    },
    {
      "cca3": "FRA",
      "name": "France"
    },
    {
      "cca3": "LUX",
      "name": "Luxembourg"
    },
    {
      "cca3": "NLD",
      "name": "Netherlands"
    },
    {
      "cca3": "POL",
      "name": "Poland"
    },
    {
      "cca3": "CHE",
      "name": "Switzerland"
    }
  ],
  "flag_url": "https://raw.githubusercontent.com/mledoze/countries/master/data/DEU.svg"
}

== tools/call get_country_details {"name": "Atlantis"} ==
isError=False
{
  "error": "no country matches 'Atlantis'",
  "suggestions": []
}

== tools/call get_country_details {"name": ""} ==
isError=False
{
  "error": "name: input must not be empty"
}


## What I learned about controlling agent context
An agent can only reach what the server chooses to expose, so the tool list is the real security and scope boundary: this server offers two read-only lookups against one fixed dataset URL, and the agent cannot make it fetch anything else. Input is the other channel to control, and validating it before any network call (empty, too long, wrong type) keeps malformed or oversized text out of the upstream request. Returning errors as data instead of raising exceptions lets the model recover on its own, but it also means whatever an upstream error message contains is passed back into the model's context, so messages should be kept short and free of internal detail. Caching and timeouts limit how much an upstream failure can affect the agent's session. Finally, the cleanest control is to make each tool narrow and typed, because a broad tool (for example, "fetch any URL") would hand the agent reach the author never intended.
