# US Startup Funding (Form D) & Corporate Triggers (8-K) B2B Radar MCP

**Track newly filed SEC Form D startup fundings (SAFEs, Seed/Series A+ placements) and Form 8-K corporate triggers (M&A, C-suite changes, partnerships) directly from official SEC EDGAR EFTS, Submissions, and Form D XML APIs — zero scraping, zero PII, zero API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label RegTech PDF & Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/us-startup-funding-radar-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/us-startup-funding-radar-mcp) | [**Preview White-Label RegTech PDF (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)<br>[**Buy US Regulatory Kit ($49/$99)**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) · [**All-Access ($99/$149)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Sandboxes, Playbook & CI Gate:** [**Free MCP Client Sandbox Tester**](https://allengoldon.github.io/mcp-client-sandbox-tester/) · [**Free MCP Config Studio**](https://allengoldon.github.io/mcp-config-studio/) · [**MCP Server SSRF & DNS-Pinning Production Guide**](https://allengoldon.github.io/guides/mcp-server-ssrf-dns-pinning-production-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

> **100% Non-Financial-Trading Scope:** Built strictly for B2B outbound sales, enterprise recruiting, and corporate development research. Provides zero trading signals, price targets, or investment advice.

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

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

No third-party dependencies required for local CLI or MCP mode (Python 3.9+ standard library only).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Scan newly funded CA/NY operating startups raising >= $1M via uvx
uvx --from git+https://github.com/allengoldon/us-startup-funding-radar-mcp \
  us-startup-funding-radar-mcp \
  --sources sec_form_d \
  --states "CA,NY" \
  --exclude-pooled-funds \
  --min-funding-usd 1000000 \
  --format markdown

# Local CLI run exporting JSON + FUNDING_RADAR_BRIEF.md
python3 -B -m src.main \
  --sources sec_form_d \
  --states "CA,NY" \
  --industries Technology \
  --min-funding-usd 1000000 \
  --exclude-pooled-funds \
  --lookback-days 14 \
  --format markdown \
  --output-json ./out/funding_signals.json \
  --output-md ./out/FUNDING_RADAR_BRIEF.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "us-startup-funding-radar": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/us-startup-funding-radar-mcp",
        "us-startup-funding-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

```json
{
  "mcpServers": {
    "us-startup-funding-radar": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/us-startup-funding-radar-mcp",
        "us-startup-funding-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 4. Hosted Cloud MCP (24×7 Zero-Maintenance)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp)
- **Apify Store Actor:** [`https://apify.com/devpulse_labs/us-startup-funding-radar-mcp`](https://apify.com/devpulse_labs/us-startup-funding-radar-mcp)

---

## Free CLI/MCP vs. Commercial White-Label Kit ($49–$99 / $99–$149 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [US Regulatory Intelligence Kit ($49 Solo / $99 Team)](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| Live SEC Form D private placements & Form 8-K corporate trigger JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP Server + Apify Cloud MCP integration | ✅ | ✅ | ✅ |
| **White-label print/PDF US Regulatory & Corporate Intelligence Dossier** ([Live Preview](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)) | — | ✅ | ✅ |
| **Automated SEC EDGAR Form D/8-K/13F + Federal Register Alert Pipelines** | — | ✅ | ✅ |
| **CRM/Outbound Enrichment Templates + Apify MCP Bridge Scripts** | — | ✅ | ✅ |
| **All 10+ RegTech, DevSecOps, AI FinOps, GEO/SEO & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Zero SaaS lock-in)** | **One-time purchase (All future v1.x updates)** |

---

## Key Capabilities

- **100% Official SEC EDGAR APIs (Zero API Keys, Zero Scraping):**
  - **SEC EDGAR Full-Text Search (EFTS):** `https://efts.sec.gov/LATEST/search-index`
  - **SEC EDGAR Submissions JSON:** `https://data.sec.gov/submissions/CIK{cik10}.json`
  - **SEC EDGAR Form D XML Archive:** `https://www.sec.gov/Archives/edgar/data/{cik}/{adsh}/primary_doc.xml`
- **Operating Startup Filtering & 8-K Event Decoder:** Extracts `total_offering_usd`, `amount_sold_usd`, `securities_offered` (`SAFE`, `Equity`, `Debt`), `industry`, `exemptions` (`Rule 506(b)`/`506(c)`), filters out VC/PE pooled investment funds (`--exclude-pooled-funds`), and decodes 8-K item codes (`1.01`, `2.01`, `2.03`, `5.02`, `3.02`) into B2B trigger categories.
- **Zero-PII, XXE-Safe & SSRF-Hardened:** Excludes Form D `relatedPersonsList`, `signatureBlock`, personal names, residential addresses, ZIP codes, EINs, and phone numbers; rejects XML `DOCTYPE`/`ENTITY`; restricts HTTPS strictly to `efts.sec.gov`, `data.sec.gov`, and `www.sec.gov` with `<= 10 req/s` SEC Fair Access throttling.

---

## Pay-Per-Event (PPE) Pricing & Input Configuration

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once per Actor run initialization | `$0.005` |
| `edgar-index-query` | Charged per official SEC EDGAR EFTS index page queried | `$0.010` |
| `filing-enriched` | Charged per deduplicated, scored corporate signal emitted | `$0.004` |

Example run (2 EFTS index pages + 20 enriched corporate signals): `$0.005 + 2 × $0.010 + 20 × $0.004 = $0.105`.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `query` / `keywords` | string / stringList | `""` / `[]` | Search keyword and OR-matched entity/industry keywords. |
| `sources` | stringList | `["sec_form_d", "sec_form_8k"]` | Official SEC feeds to query (`sec_form_d`, `sec_form_8k`). |
| `states` / `industries` | stringList | `[]` | US state (`CA`, `NY`, `TX`) and Form D industry/SIC filters. |
| `minFundingUsd` / `excludePooledFunds` | integer / boolean | `0` / `false` | Minimum offering floor and operating-startup-only filter. |
| `lookbackDays` / `maxOutputItems` | integer | `7` / `20` | Calendar lookback (`1`–`90`d) and max ranked signals (`1`–`200`). |
| `userAgent` / `maxBudgetCents` | string / integer | `""` / `0` | Custom SEC Fair Access `User-Agent` and optional soft budget cap. |

### Exposed MCP Tools & Resources

- **Tools:** `search_us_funding_signals`, `get_funding_radar_brief`, `list_supported_sources`
- **Resources:** `funding-radar://sources`, `funding-radar://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `FUNDING_RADAR_BRIEF.md`.

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Upgrade to Executive RegTech Briefs, CI/CD PR Gates & 24×7 Hosted MCP

- **Vertical Toolkit:** [**US Regulatory Intelligence Kit ($49 Solo / $99 Team)**](https://havsoul.gumroad.com/l/us-regulatory-sec-federal-register-pack) — Printable white-label RegTech HTML/PDF dossier ([**Live Preview**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html) — press `Cmd/Ctrl+P` to test PDF export), automated SEC Form D/8-K/13F + Federal Register pipelines, and Apify MCP bridge scripts.
- **Full 10-in-1 Engineering, RegTech, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Install [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate) ([Source](https://github.com/allengoldon/devpulse-ai-ready-pr-gate)).
- **24×7 Hosted Cloud MCP & Apify Store:** Run zero-config scheduled jobs on [Apify Store (`devpulse_labs/us-startup-funding-radar-mcp`)](https://apify.com/devpulse_labs/us-startup-funding-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/us-startup-funding-radar-mcp) · [GitHub Source](https://github.com/allengoldon/us-startup-funding-radar-mcp).
