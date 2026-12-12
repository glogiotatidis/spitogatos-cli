---
name: spitogatos
description: Search spitogatos.gr real-estate listings from the terminal and read the JSON. Use when the user asks to find homes/property for sale or rent in Greece, inspect one listing, or check the search session; every command supports --json.
---

# spitogatos

`spitogatos` is an agent-first, read-only CLI for
[spitogatos.gr](https://www.spitogatos.gr). One JSON document per invocation,
no prompts. It never invents prices, areas, or dates: missing is `null`.

## Setup (once — Imperva cookie)

The site is behind Imperva. Without a saved `reese84` cookie every live
command fails with exit 4 / `blocked`. Earn one politely (bursting gets the
IP flagged, even in a real browser — one request per search, never loop):

```bash
spitogatos session bootstrap --json     # Playwright Chromium earns the cookie (pip install ".[browser]")
spitogatos session status --check       # one live request proves it
# or: spitogatos session import --cookie 'reese84=...'   # cookie value you obtained yourself
```

## Commands

```bash
spitogatos search athina-kentro -n 5 --json
spitogatos search https://www.spitogatos.gr/pwliseis-diamerismata/athina-kentro --json
spitogatos search glyfada --sale --ptype apartment -n 10 --json
spitogatos search athina-kentro --rent -n 2 --json
spitogatos areas "Παγκράτι" --json
spitogatos search "Παγκράτι" --area-id 6013 --min-price 100000 --max-price 200000 --bedrooms 2 --json
spitogatos show 1121493485 --json
spitogatos show https://www.spitogatos.gr/aggelia/1121493485 --json
spitogatos info --json
```

- `search QUERY`: an area slug (`athina-kentro`, `glyfada`,
  `thessaloniki-kentro`), a full spitogatos search URL (paste what the
  browser shows — always works), or a label with `--area-id N` (numeric site
  area id from `areas`; JSON via `n_api`, server-side filters, `pagination`
  block, `url: null` on results). Rent `land` slugs are unverified — use a
  URL or `--area-id` there.
- `areas TERM`: `[{id, slug, name, full_name, parent_id, parent_slug, level}]`.
- Filters `--min-price/--max-price/--min-area/--max-area/--bedrooms`:
  server-side with `--area-id`, client-side over the fetched HTML page
  otherwise. `-n` max 100.

## Reading the JSON

- `search` → `{ok, command, query, source_url, total, count, results[]}`;
  `count == len(results)`. Result:
  `{id, url, title, price_eur, area_sqm, bedrooms, bathrooms, floor,
  location, description, image_url, latitude, longitude, agent_name,
  updated_at}`. HTML results have a real `/aggelia/` url; `n_api` results
  use the payload property id and `url` is `null` — do not construct an
  aggelia URL from it.
- `show` → `{ok, command, id, listing{...same fields}}`.
- `session status` → cookie presence only, never the value;
  `import|bootstrap` → `{saved:true}`; `clear` → `{cleared:bool}`.
- Errors: `{"ok": false, "error": {code, message}}`.

## Exit codes

0 success (zero results included) · 1 runtime/parse · 2 usage
(`invalid_query`, `invalid_id`) · 3 login required (reserved) ·
4 network/upstream/**Imperva `blocked`** · 130 interrupted.

## Rules for assistants

- Use `--json`; parse stdout, do not scrape the table.
- On `blocked` (exit 4): stop, then refresh the cookie:
  `spitogatos session bootstrap` (or `session import` with a value the
  user obtained) → `spitogatos session status --check` → retry the
  original command **once**. If still blocked, wait and tell the user;
  never loop. The CLI never reads cookies from the user's other browsers,
  and no command prints a cookie value.
- Prices are EUR numbers (`€130.000` on the site = `130000.0`); areas are
  m²; `updated_at` is the site's display string, pass it through as-is.
- Confirm before any purchase/contact step: this CLI is read-only and has
  no contact, favourites, or account features.
- Never print `~/.config/spitogatos-cli/cookies.json`.
- Respect the site: a handful of searches per request, no bulk scraping.

## Install

```bash
pipx install .
pip install ".[curl]"      # recommended transport
pip install ".[browser]" && playwright install chromium   # for session bootstrap
```

State: `~/.config/spitogatos-cli/` (0600), override `SPITOGATOS_CONFIG_DIR`.
