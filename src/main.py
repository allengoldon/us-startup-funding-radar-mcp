"""Apify Actor and local CLI entrypoint for US Startup Funding & Corporate Triggers Radar."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import RadarEngine
from src.mcp_server import run_mcp_stdio
from src.models import RadarConfig, SUPPORTED_SOURCES


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="us-startup-funding-radar-mcp",
        description=(
            "Query live SEC EDGAR Form D startup fundings and Form 8-K corporate triggers "
            "for B2B sales, recruiting, and consulting intelligence."
        ),
    )
    parser.add_argument("--query", type=str, default="", help="Optional search query.")
    parser.add_argument(
        "--keywords",
        type=str,
        default="",
        help="Optional comma-separated keywords (OR-matched across entity metadata).",
    )
    parser.add_argument(
        "--sources",
        type=str,
        default=",".join(SUPPORTED_SOURCES),
        help="Comma-separated sources: sec_form_d,sec_form_8k.",
    )
    parser.add_argument(
        "--states",
        type=str,
        default="",
        help="Optional comma-separated US state codes or names (e.g. CA,NY,TX).",
    )
    parser.add_argument(
        "--industries",
        type=str,
        default="",
        help="Optional comma-separated industry or SIC filters (e.g. Technology,Biotechnology).",
    )
    parser.add_argument(
        "--item-codes-8k",
        type=str,
        default="",
        help="Optional comma-separated Form 8-K item codes (e.g. 1.01,2.01,5.02).",
    )
    parser.add_argument(
        "--min-funding-usd",
        type=float,
        default=0.0,
        help="Minimum disclosed offering or amount sold in USD.",
    )
    parser.add_argument(
        "--exclude-pooled-funds",
        action="store_true",
        help="Exclude VC/PE pooled investment funds from Form D results.",
    )
    parser.add_argument(
        "--include-amendments",
        action="store_true",
        help="Include Form D/A and Form 8-K/A amendment filings.",
    )
    parser.add_argument(
        "--no-enrich",
        action="store_true",
        help="Skip Form D XML and SEC Submissions JSON enrichment.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=7,
        help="Lookback window in calendar days (1-90).",
    )
    parser.add_argument(
        "--max-pages-per-source",
        type=int,
        default=1,
        help="Max EFTS index pages per source (1-5).",
    )
    parser.add_argument(
        "--max-enrichments",
        type=int,
        default=25,
        help="Max candidate filings to enrich via Form D XML / Submissions JSON.",
    )
    parser.add_argument(
        "--max-output-items",
        type=int,
        default=20,
        help="Max ranked signals to return (1-200).",
    )
    parser.add_argument(
        "--user-agent",
        type=str,
        default=None,
        help="Optional SEC-compliant User-Agent header.",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write the full JSON report.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write the Markdown intelligence brief.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> RadarConfig:
    raw: Dict[str, Any] = {
        "query": args.query,
        "keywords": args.keywords,
        "sources": args.sources,
        "states": args.states,
        "industries": args.industries,
        "item_codes_8k": args.item_codes_8k,
        "min_funding_usd": args.min_funding_usd,
        "exclude_pooled_funds": args.exclude_pooled_funds,
        "include_amendments": args.include_amendments,
        "enrich_details": not args.no_enrich,
        "lookback_days": args.lookback_days,
        "max_pages_per_source": args.max_pages_per_source,
        "max_enrichments": args.max_enrichments,
        "max_output_items": args.max_output_items,
    }
    if args.user_agent is not None:
        raw["user_agent"] = args.user_agent
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return RadarConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        env_user_agent=os.environ.get("SEC_EDGAR_USER_AGENT"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[RadarEngine] = None,
) -> int:
    """Execute the standalone CLI or MCP stdio server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or RadarEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_brief, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_brief)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime with PPE charging and Dataset/KV outputs."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        raw_input = await Actor.get_input() or {}
        config = RadarConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_user_agent=os.environ.get("SEC_EDGAR_USER_AGENT"),
        )
        engine = RadarEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        if result.signals:
            await Actor.push_data([s.to_dict() for s in result.signals])

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "FUNDING_RADAR_BRIEF.md",
            result.markdown_brief,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed US Startup Funding Radar run: scanned={result.total_scanned}, "
            f"enriched={result.total_enriched}, returned={result.total_returned}, "
            f"total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
