# US Startup Funding (Form D) & Corporate Triggers (8-K) B2B Radar MCP

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-allengoldon-us-startup-funding-radar-mcp-ead756a7/badge.svg)](https://www.tensorblock.co/mcp/servers/github-allengoldon-us-startup-funding-radar-mcp-ead756a7)

Monitor newly filed **SEC Form D private startup fundings** (SAFEs, equity rounds, Seed/Series A+ placements) and **SEC Form 8-K corporate event triggers** (M&A acquisitions, C-suite leadership changes, material partnerships, debt/credit facilities) directly from official **SEC EDGAR EFTS, Submissions JSON, and Form D XML APIs**.

> **Run 24×7 Hosted or Upgrade Your Workflow:**
> - **Run Hosted on Apify Store / Cloud MCP:** [Apify Store (`devpulse_labs/us-startup-funding-radar-mcp`)](https://apify.com/devpulse_labs/us-startup-funding-radar-mcp) · [One-Click Hosted MCP (`mcp.apify.com`)](https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp) · [GitHub Source](https://github.com/allengoldon/us-startup-funding-radar-mcp)
> - **Need Ready-to-Use US SEC EDGAR, Form D/8-K & Federal Register Workflows?** → [**US Regulatory, SEC EDGAR & Federal Register Intelligence Pack**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) · [**Live White-Label RegTech Brief Preview (`Cmd/Ctrl+P` → PDF)**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)
> - **Get All 10+ Engineering, GEO, DevSecOps & MCP Kits (Save 60%+):** → [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle)
> - **Enforce Automated GitHub CI/CD PR Blocking Gates:** → [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

Built for **B2B sales teams, enterprise account executives, executive recruiters, M&A/consulting firms, and AI agents** that need structured, deduplicated, zero-PII corporate lead intelligence without brittle scraping, API keys, or personal data risk.

> **100% Non-Financial-Trading Scope:** Designed strictly for B2B commercial outreach, recruiting, and corporate development research. Provides zero trading signals, price targets, or investment recommendations.

---

## Live Sample Output (Real Engine JSON + `FUNDING_RADAR_BRIEF.md`)

Running `us-startup-funding-radar-mcp` turns fresh SEC Form D private placements and Form 8-K corporate events into Zero-PII B2B outbound intelligence:

```json
{
  "source": "sec_form_d",
  "signal_id": "0001984321-26-000014",
  "form_type": "D",
  "company_name": "Vektor Cloud Systems Inc.",
  "state": "CA",
  "industry": "Software",
  "entity_category": "operating_startup",
  "round_stage_hint": "Series A / Growth Equity",
  "total_offering_usd": 18500000.0,
  "amount_sold_usd": 15250000.0,
  "filing_date": "2026-12-10",
  "signal_tier": "high",
  "priority_score": 89.0,
  "filing_url": "https://www.sec.gov/Archives/edgar/data/1984321/000198432126000014/primary_doc.xml"
}
```

Sample `FUNDING_RADAR_BRIEF.md` Top Ranked Corporate Signals:

| # | Score | Tier | Form | Entity | State | Industry | Amount / Trigger | Filing Date |
| ---: | ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | 89.0 | high | `D` | [Vektor Cloud Systems Inc.](https://www.sec.gov/Archives/edgar/data/1984321/000198432126000014/primary_doc.xml) | CA | Software | $15.25M sold / $18.50M | 2026-12-10 |

---

## Key Capabilities

- **100% Official SEC EDGAR APIs (Zero API Keys, Zero Scraping):**
  - **SEC EDGAR Full-Text Search (EFTS):** `https://efts.sec.gov/LATEST/search-index`
  - **SEC EDGAR Submissions JSON:** `https://data.sec.gov/submissions/CIK{cik10}.json`
  - **SEC EDGAR Form D XML Archive:** `https://www.sec.gov/Archives/edgar/data/{cik}/{adsh}/primary_doc.xml`
- **SEC Fair-Access Compliant:** Sends a configurable SEC-compliant `User-Agent` header (`AppName/Version (contact@domain)`) and enforces built-in request throttling (`<= 10 req/s` fair access rate).
- **Entity-Level Funding & Operating Startup Detection:** Extracts `total_offering_usd`, `amount_sold_usd`, `amount_remaining_usd`, `securities_offered` (e.g., `SAFE`, `Equity`, `Debt`), `industry`, `year_of_inc`, `exemptions` (`Rule 506(b)`, `Rule 506(c)`, `Rule 504`), and separates **operating startups** from **pooled investment funds** (`excludePooledFunds`).
- **8-K Corporate Event Decoder:** Automatically maps SEC Form 8-K item codes (`1.01` Material Agreement, `2.01` Acquisition/Disposition, `2.03` Debt Facility, `5.02` C-Suite/Director Change, `3.02` Equity Placement) into actionable B2B trigger categories.
- **Zero-PII Compliance by Design:** Extracts corporate entity metadata only. Form D `relatedPersonsList`, `signatureBlock`, `salesCompensationList`, personal names, residential/street addresses, ZIP codes, EINs, and phone numbers are strictly excluded, and free-text notes are scrubbed for emails and phone numbers.
- **SSRF-Hardened Networking:** Enforces HTTPS-only connections to `efts.sec.gov`, `data.sec.gov`, and `www.sec.gov`, blocks private/loopback/link-local/IMDS IP resolutions, validates redirects, and caps response sizes.
- **Exact Micro-USD PPE Ledger:** Supports Apify Pay-Per-Event (PPE) billing with `math.isfinite()` protection for Unlimited runs and graceful soft-stopping under finite budget caps.

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once per Actor run initialization | `$0.005` |
| `edgar-index-query` | Charged per official SEC EDGAR EFTS index page queried | `$0.010` |
| `filing-enriched` | Charged per deduplicated, scored corporate signal emitted | `$0.004` |

Example run (2 sources × 1 EFTS index page = 2 API index queries, 20 enriched corporate signals): `$0.005 + 2 × $0.010 + 20 × $0.004 = $0.105`.

---

## Input Configuration

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `query` | string | `""` | Optional search keyword (applied server-side on Form 8-K full-text search and locally across enriched Form D metadata). |
| `keywords` | stringList | `[]` | Optional OR-matched keywords across entity names, industries, securities, and 8-K item descriptions. |
| `sources` | stringList | `["sec_form_d", "sec_form_8k"]` | Official SEC feeds to query (`sec_form_d`, `sec_form_8k`). |
| `states` | stringList | `[]` | Optional US state filter (e.g., `["CA", "NY", "TX"]` or `["California"]`). |
| `industries` | stringList | `[]` | Optional Form D industry group or SIC keywords (e.g., `["Technology", "Biotechnology"]`). |
| `itemCodes8k` | stringList | `[]` | Optional SEC Form 8-K item codes (e.g., `["1.01", "2.01", "5.02"]`). |
| `minFundingUsd` | integer | `0` | Minimum disclosed offering or amount sold in USD (`0` disables floor). |
| `excludePooledFunds` | boolean | `false` | Exclude VC/PE/hedge pooled investment funds to focus strictly on operating startups. |
| `includeAmendments` | boolean | `false` | Include `D/A` and `8-K/A` amendment filings alongside initial submissions. |
| `enrichDetails` | boolean | `true` | Fetch Form D `primary_doc.xml` and `data.sec.gov/submissions` JSON for rich metadata. |
| `lookbackDays` | integer | `7` | Lookback window in calendar days (`1`–`90`). |
| `maxPagesPerSource` | integer | `1` | Maximum EFTS index pages (100 hits/page) per source (`1`–`5`). |
| `maxEnrichments` | integer | `25` | Maximum candidate filings to enrich via Form D XML / Submissions JSON (`1`–`100`). |
| `maxOutputItems` | integer | `20` | Maximum ranked corporate signals emitted (`1`–`200`). |
| `userAgent` | string | `""` | Optional custom SEC-compliant `User-Agent` header (`App/Ver (contact@domain)`). |
| `maxBudgetCents` | integer | `0` | Optional soft budget cap in USD cents (`0` inherits Apify spending limit). |

---

## Output Artifacts

1. **Dataset (`items`):** Ranked, deduplicated corporate signal objects containing `priority_score`, `signal_tier`, `source`, `form_type`, `company_name`, `cik`, `accession_number`, `entity_category`, `is_pooled_fund`, `state`, `city`, `industry`, `sic_code`, `total_offering_usd`, `amount_sold_usd`, `securities_offered`, `exemptions`, `round_stage_hint`, `item_codes`, `item_descriptions`, `trigger_categories`, `filing_date`, and `filing_url`.
2. **Key-Value Store `OUTPUT`:** Full JSON execution report with per-source telemetry, enrichment counts, deduplication metrics, PPE billing breakdown, and returned signals.
3. **Key-Value Store `FUNDING_RADAR_BRIEF.md`:** Executive Markdown B2B brief with source coverage table, ranked signals table, and top-10 lead intelligence cards.

---

## Local CLI Usage

No third-party dependencies are required for local CLI or MCP mode (Python 3.9+ standard library only).

```bash
# Scan recent SEC Form D operating startups and Form 8-K triggers (JSON output)
python3 -B -m src.main --exclude-pooled-funds --max-output-items 10

# Target California & New York technology startups raising >= $1M and export Markdown brief
python3 -B -m src.main \
  --sources sec_form_d \
  --states CA,NY \
  --industries Technology \
  --min-funding-usd 1000000 \
  --exclude-pooled-funds \
  --lookback-days 14 \
  --format markdown \
  --output-json ./out/funding_signals.json \
  --output-md ./out/FUNDING_RADAR_BRIEF.md
```

---

## MCP Server Integration (JSON-RPC 2.0 over stdio)

Start the MCP server directly:

```bash
python3 -B -m src.main --mcp
```

Example MCP client configuration (Claude Desktop / Cursor / Windsurf):

```json
{
  "mcpServers": {
    "us-startup-funding-radar": {
      "command": "python3",
      "args": ["-B", "-m", "src.main", "--mcp"],
      "cwd": "/path/to/us-startup-funding-radar-mcp"
    }
  }
}
```

### Exposed MCP Tools

- `search_us_funding_signals`: Queries SEC EDGAR Form D + Form 8-K feeds with entity-level enrichment, deduplication, B2B lead scoring, and PPE ledger telemetry.
- `get_funding_radar_brief`: Returns an executive Markdown B2B intelligence brief ready for CRM, Slack, or outbound account planning.
- `list_supported_sources`: Returns official SEC EDGAR endpoint catalog, Form 8-K item reference, and zero-PII policy.

### Exposed MCP Resources

- `funding-radar://sources`: JSON catalog of supported official SEC EDGAR APIs.
- `funding-radar://pricing`: JSON Pay-Per-Event pricing schedule.

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Upgrade to Production Automation, White-Label Packs & 24×7 Hosted MCP

- **Vertical Toolkit:** [**US Regulatory, SEC EDGAR & Federal Register Intelligence Pack**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) — Automated B2B corporate trigger pipelines, SEC Form D / 8-K / 13F / XBRL briefs, Federal Register deadline alerts, and Apify MCP bridge scripts.
- **Full 10-in-1 Engineering, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock the [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Enforce OpenAPI diffs, security headers, `llms.txt`, and SSRF checks on every PR with [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate).
- **24×7 Hosted Cloud MCP & Apify Store:** Run zero-config scheduled jobs on [Apify Store (`devpulse_labs/us-startup-funding-radar-mcp`)](https://apify.com/devpulse_labs/us-startup-funding-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp) · [GitHub Source](https://github.com/allengoldon/us-startup-funding-radar-mcp).
