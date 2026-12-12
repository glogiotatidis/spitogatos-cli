# spitogatos-cli

Search [spitogatos.gr](https://www.spitogatos.gr) real-estate listings from the
terminal. Agent-first: one JSON document per invocation, stable exit codes, no
prompts, no invented data. Read-only; no accounts, no checkout.

## Install

```bash
pipx install .
# or from a checkout
python -m venv .venv && . .venv/bin/pip install -e ".[dev]"
spitogatos --version
```

Optional extras:

```bash
pip install ".[curl]"     # curl-cffi browser impersonation transport (recommended live)
pip install ".[browser]"  # Playwright, only for `session bootstrap`
playwright install chromium
```

## First run: the Imperva cookie

spitogatos.gr sits behind Imperva. Plain requests get a
`Pardon Our Interruption` page until a real browser solves the Reese84
challenge and earns a `reese84` cookie. The CLI stores that cookie
(mode 0600) and replays it; **without it (or after it expires) every live
command fails with exit 4, code `blocked`**. Get one, politely — bursts get
the IP flagged again, so do not loop searches:

```bash
spitogatos session bootstrap --json        # Playwright Chromium earns the cookie
# or, with a cookie value you obtained yourself:
spitogatos session import --cookie 'reese84=...' --json
spitogatos session status --check          # one GET / proves the cookie
```

Agent flow: run the command → on `blocked`, refresh via
`session bootstrap` (or `session import`) → `session status --check` →
retry **once**. The CLI never reads cookies from the user's other
browsers. For CI, the `SPITOGATOS_COOKIE` secret (set by the repo owner,
never committed) is imported by `live.yml` on the self-hosted runner.

## Quickstart

```bash
spitogatos search athina-kentro -n 5 --json
spitogatos search https://www.spitogatos.gr/pwliseis-diamerismata/athina-kentro -n 5
spitogatos show 1121493485 --json
spitogatos info --json
```

`--json` may go on the command or its subcommand. When stdout is not a TTY,
JSON is the default.

## Commands

| Command | What it does |
|---|---|
| `spitogatos search QUERY [-n N]` | listings for an area slug or a full spitogatos search URL |
| `spitogatos areas TERM [-n N]` | area ids by name (feeds `--area-id`) |
| `spitogatos show ID_OR_URL` | one listing (`/aggelia/<id>`) in full |
| `spitogatos session status [--check]` | saved Imperva cookie state; `--check` makes one request |
| `spitogatos session import --cookie V` | save a `reese84` value (or `name=value`) |
| `spitogatos session bootstrap [--headed]` | earn the cookie with Playwright Chromium |
| `spitogatos session clear` | delete saved cookies |
| `spitogatos info` | base URL, config dir, cookie state, version (offline) |

### search

`QUERY` is any of:

- a full spitogatos search URL (paste what the browser shows) — used as-is;
- an area slug for sale searches, e.g. `athina-kentro`, `glyfada`,
  `thessaloniki-kentro` (slugs come from the site's own SEO links);
- with `--area-id N` (numeric site area id, e.g. `100`), QUERY is a label and
  results come from the site's `n_api` JSON instead of the HTML page.

Flags: `--sale` (default) / `--rent`, `--ptype apartment|house|residential|commercial|land`,
`-n/--limit N` (1–100, default 10), `--offset N` (n_api only),
`--min-price/--max-price/--min-area/--max-area/--bedrooms`
(server-side with `--area-id`; client-side over the fetched HTML page
otherwise).

Slug → SEO path (all live-verified):
sale: `apartment`→`pwliseis-diamerismata`, `house`→`pwliseis-monokatoikies`,
`residential`→`pwliseis-katoikies`, `commercial`→`pwliseis-epaggelmatikoi_xwroi`,
`land`→`pwliseis-gi`; rent: same pattern with `enoikiaseis-*` (rent `land`
has no verified slug — use a URL or `--area-id`).

```json
{
  "ok": true, "command": "search", "query": "athina-kentro",
  "source_url": "https://www.spitogatos.gr/pwliseis-diamerismata/athina-kentro",
  "total": 30258, "count": 2,
  "results": [
    {
      "id": "1121493485", "url": "https://www.spitogatos.gr/aggelia/1121493485",
      "title": "Διαμέρισμα, 70τ.μ.", "price_eur": 130000.0, "area_sqm": 70,
      "bedrooms": 2, "bathrooms": 2, "floor": null,
      "location": "Κέντρο Παγκρατίου (Αθήνα - Κέντρο)",
      "description": "Κωδικός Ακινήτου: #14372 – ...",
      "image_url": null, "latitude": null, "longitude": null,
      "agent_name": null, "updated_at": "12/12/2026"
    }
  ]
}
```

n_api results use the property `id` from the payload and their `url` is
`null` (the map payload carries no `/aggelia/` id); HTML results carry the
aggelia id. `count` always equals `len(results)`; `total` is the site's own
result count when it states one, else `null`.

### areas

```json
{"ok": true, "command": "areas", "query": "Παγκράτι", "count": 1,
 "results": [{"id": "6013", "slug": "pagkrati", "name": "Παγκράτι",
              "full_name": "Παγκράτι (Αθήνα - Κέντρο)", "parent_id": "100",
              "parent_slug": "athina-kentro", "level": 4}]}
```

Use `id` as `--area-id`. With `--area-id`, `search` hits
`/n_api/v1/properties/search-results` (30/page, `pagination` block in the
output) with server-side filters; results then carry the internal property
id and `url: null`, exactly like the map endpoint.

### show

```json
{
  "ok": true, "command": "show", "id": "1121493485",
  "listing": { "id": "...", "url": "...", "title": "...", "price_eur": 130000.0,
               "area_sqm": 70, "bedrooms": 2, "bathrooms": 2, "floor": 0,
               "location": "...", "description": "...",
               "image_url": "...", "latitude": null, "longitude": null,
               "agent_name": null, "updated_at": null }
}
```

### session / info

`session status` → `{ok, command:"session", action:"status", has_cookie,
cookie_file, cookie_name: "reese84"|null, checked: bool, blocked: bool|null}`.
`session import|bootstrap` → `{..., action:"import"|"bootstrap", saved: true}`.
`session clear` → `{..., action:"clear", cleared: bool}`. Cookie values are
never printed.

Errors:

```json
{"ok": false, "error": {"code": "blocked", "message": "..."}}
```

Rules: counts equal array lengths; missing values are `null`; prices are
numbers (EUR); the site's own Greek text is preserved as UTF-8.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success (including zero results) |
| 1 | runtime, parse, or business failure |
| 2 | usage / validation |
| 3 | login required (reserved; guest-only CLI today) |
| 4 | network, upstream HTTP, or Imperva `blocked` |
| 130 | interrupted |

Error codes: `invalid_query`, `invalid_id`, `usage`, `blocked`,
`network_error`, `upstream_status`, `parse_error`, `not_found`,
`browser_unavailable`, `no_cookie`, `internal_error`.

## Notes that cost time to learn

- Every path on www.spitogatos.gr is behind Imperva/Reese84. A valid
  `reese84` cookie + a plain Chrome UA replays from Python (proven with both
  `urllib` and `curl-cffi`); no cookie = `Pardon Our Interruption`.
- Bursting requests gets the IP flagged — even the real browser then sees the
  block page. One search = one request; never retry a `blocked` response in a
  loop. Wait, then `session bootstrap` again.
- `robots.txt` disallows `*/map-search*` and `*/anazitisi-xarti*`; this CLI
  uses the normal `pwliseis-*` pages and the keyword `n_api`, never map search.
- Money on cards is Greek-formatted: `€130.000` means 130000, not 130.
- `areas` names come back in Greek when the request sends `el-GR`; the
  `n_api` geography/description text language follows `Accept-Language`.
- The `n_api` map payload (`/n_api/v1/properties/search-results-map`) groups
  properties by map pin and its `id` is **not** the `/aggelia/` id.
- Dates on cards are display strings (`12/12/2026`); they are passed through,
  not converted — timezone/format guessing would invent data.
- Cookies live in `~/.config/spitogatos-cli/cookies.json` (mode 0600,
  override `SPITOGATOS_CONFIG_DIR`). The cookie is a bot-check token bound to
  this IP/UA; it expires and must be re-earned. It is not an account login.

## Layout

```
spitogatos_cli/_http.py   transport (urllib, optional curl-cffi) + cookie jar
spitogatos_cli/parse.py   pure HTML/JSON -> dict normalization
spitogatos_cli/store.py   config dir, 0600 files
spitogatos_cli/api.py     endpoints, workflows, coded errors
spitogatos_cli/browser.py optional Playwright cookie bootstrap (lazy import)
spitogatos_cli/cli.py     argparse, JSON/table output, exit codes
tests/                    offline first; live tests are opt-in
```

If the markup changes, touch `parse.py`. If an endpoint changes, touch
`api.py`. The CLI surface stays put.

## Tests

```bash
pytest                                   # offline; no network
SPITOGATOS_LIVE=1 pytest -m live         # real site; needs a valid cookie
```

Live tests run from a flagged IP may legitimately return `blocked` (exit 4);
that is the site's answer, not a parser failure.

## Security

- `*.har`, `cookies.json`, `session.json`, `.env` are git-ignored.
- No passwords exist in this CLI; there is no account login.
- Cookies are personal data: do not print, log, or share them.

## Deliberately unsupported

Account login, favourites, contact-agent forms, listing creation, map
search, checkout/payment (n/a), bulk scraping.
