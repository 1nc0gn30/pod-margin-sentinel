<p align="center">
  <img src="assets/hero-banner.svg" alt="POD Margin Sentinel: Profit margin calculator, break-even solver, fee simulator, and MCP server" width="100%" />
</p>

<h1 align="center">POD Margin Sentinel</h1>

<p align="center">Zero-dependency Python 3.10+ margin engine and fee calculator for print-on-demand sellers across Etsy, Shopify, and TikTok Shop.</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-2.5.0-blue?style=flat-square" alt="version 2.5.0" />
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square" alt="python 3.10 plus" />
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="license MIT" />
  <img src="https://img.shields.io/badge/deps-0-lightgrey?style=flat-square" alt="zero dependencies" />
</p>

| Platforms modeled | MCP stdio tools | HTTP routes | Runtime dependencies |
| --- | --- | --- | --- |
| 5 | 6 | 8 | 0 |

## 30-Second Quickstart

```bash
git clone https://github.com/1nc0gn30/pod-margin-sentinel.git
cd pod-margin-sentinel
pip install -e .
./bin/pod-margin-sentinel --help
pod-margin-sentinel calc --retail 28.00 --wholesale 9.50 --shipping 4.99 --platform etsy_organic
pod-margin-sentinel server --port 8120
```

Open the workstation at `http://127.0.0.1:8120`. Zoth Studio dossier: https://zoth.nullai.tech/tools/pod-margin-sentinel

## What It Does

- **Multi-channel fee modeling**: Calculates transaction, gateway payment processing, listing, and ad fees for:
  - `etsy_organic`: 6.5% transaction fee + 3.0% + $0.25 payment processing + $0.20 auto-renew listing fee.
  - `etsy_offsite_ads_15`: Standard 15% Etsy Offsite Ads fee tier (capped at $100 per order).
  - `etsy_offsite_ads_12`: High-volume 12% Etsy Offsite Ads fee tier.
  - `shopify_payments`: 2.9% + $0.30 credit card gateway processing.
  - `tiktok_shop`: 6.0% commission + 2.9% payment processing.
- **Break-even solving**: Calculates exact retail price required to achieve $0.00 net profit after base manufacturing costs, supplier shipping, and marketplace percentages.
- **Target margin recommendations**: Solves for retail price to hold margin floors (e.g., 30%, 40%, 50%, 65%); margins above the fee ceiling raise `ValueError` instead of returning a price.
- **Coupon stress testing**: Simulates discount tiers (10%, 15%, 20%, 25%, 30%) and reports the exact maximum coupon percentage before margins fall below the set floor.
- **Catalog benchmarks**: Bundled wholesale cost references for standard POD items (tees, hoodies, mugs, canvases, journals) across Printify and Gelato.
- **Loopback workstation and MCP server**: Local HTTP API with static browser UI from `public/`, plus a 6-tool MCP stdio server over JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`).

```mermaid
flowchart LR
    A[Retail price + COGS] --> B[Fee schedule: etsy / shopify / tiktok]
    B --> C{Interface}
    C -->|CLI| D[calc / compare / breakeven / coupon]
    C -->|HTTP 127.0.0.1:8120| E["POST /api/calculate, /api/compare, /api/break_even, /api/coupon_stress"]
    C -->|MCP stdio| F["6 margin_* tools"]
    D --> G[Net profit + margin percent]
    E --> G
    F --> G
```

## CLI and API reference

| Command / Route | Purpose |
| --- | --- |
| `pod-margin-sentinel status` | Check service status and catalog benchmarks (`--json` for JSON) |
| `pod-margin-sentinel calc --retail 28.00 --wholesale 9.50 --shipping 4.99 --platform etsy_organic` | Order profit, fee breakdown, COGS, net profit and margin |
| `pod-margin-sentinel compare --retail 28.00 --wholesale 9.50 --shipping 4.99` | Net profit compared across all platforms |
| `pod-margin-sentinel breakeven --wholesale 9.50 --shipping 4.99 --target-margin 35.0` | Break-even price and target-margin price |
| `pod-margin-sentinel coupon --retail 28.00 --wholesale 9.50 --shipping 4.99 --min-margin 15.0` | Coupon tiers 10-30% against a margin floor |
| `pod-margin-sentinel benchmarks` | List catalog wholesale benchmarks |
| `pod-margin-sentinel server --port 8120` | Launch local HTTP workstation on `127.0.0.1:8120` |
| `pod-margin-sentinel mcp` | Launch MCP stdio server |
| `GET /health`, `GET /api/health` | Service health and uptime |
| `GET /api/stats` | Request telemetry and uptime |
| `GET /api/benchmarks` | Bundled catalog benchmarks |
| `POST /api/calculate` | Order profit metrics JSON payload |
| `POST /api/compare` | Multi-channel comparison JSON payload |
| `POST /api/break_even` | Break-even solver JSON payload |
| `POST /api/coupon_stress` | Coupon evaluation JSON payload |
| MCP `margin_calculate_order_profit` | Gross revenue, fee breakdown, COGS, net profit and margin |
| MCP `margin_simulate_offsite_ads` | Offsite Ads fee simulation |
| MCP `margin_recommend_retail_price` | Retail price for a target margin |
| MCP `margin_compare_platforms` | Side-by-side comparison across marketplaces |
| MCP `margin_calculate_break_even` | Zero-profit price |
| MCP `margin_evaluate_coupon_safety` | Discount tiers against a margin threshold |

## Install

```bash
git clone https://github.com/1nc0gn30/pod-margin-sentinel.git
cd pod-margin-sentinel
pip install -e .
```

Or run without installing:

```bash
./bin/pod-margin-sentinel --help
```

## Configuration

The margin engine and benchmark lookup run offline with no API keys or environment variables required.

Optional environment variables:

- `MARGIN_SENTINEL_PORT`: Listening port for the HTTP daemon (default: `8120`).
- `ZOTH_BIND_HOST`: Bind interface (default: `127.0.0.1`).

The HTTP server binds to `127.0.0.1` by default and only accepts browser requests from `localhost` / `127.0.0.1` / `[::1]` origins.

<details>
<summary>Repository tree</summary>

```text
src/pod_margin_sentinel/
├── fee_structures.py   # Fee schedules and catalog benchmarks
├── margin_engine.py    # Profitability calculations, break-even solver, coupon stress tester
├── mcp_server.py       # MCP stdio server (JSON-RPC 2.0: initialize, tools/list, tools/call)
├── server.py           # Loopback HTTP API + static workstation from public/
└── cli.py              # `pod-margin-sentinel` entry point
bin/pod-margin-sentinel      # Runs the CLI from checkout
bin/pod-margin-sentinel-tui  # Braille TUI and benchmark harness
public/                      # Browser workstation (calculator, comparison table, coupon matrix)
tests/                       # unittest suite (pytest-compatible)
```

</details>

## Port

Default HTTP port: `8120`.

## License

MIT License. Engineered by **Neal Frazier Tech (`@1nc0gn30`) • [NullAI Platform](https://nullai.tech)**. Copyright (c) 2026 [Neal Frazier](https://nealfrazier.tech).
Optional support: [Buy Us a Coffee (Stripe)](https://buy.stripe.com/3cIfZg27PdKo2D64Ocfw40X) · Solana Tip: `GG2eQbVh8ut1BK6j1A2tz7pSySdLpD38BgyEhGcxdXoK`.
