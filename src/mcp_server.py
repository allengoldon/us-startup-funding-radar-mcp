"""JSON-RPC 2.0 stdio Model Context Protocol (MCP) Server for US Startup Funding Radar."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.engine import RadarEngine
from src.models import RadarConfig
from src.sources import get_supported_sources_catalog

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return {"pricingModel": "PAY_PER_EVENT", "events": []}


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_us_funding_signals",
        "description": (
            "Search official SEC EDGAR Form D private placements (newly funded startups, SAFEs, "
            "equity rounds) and Form 8-K corporate triggers (M&A, leadership changes, partnerships, "
            "credit facilities) with B2B lead scoring, state/industry filtering, and zero PII."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional search keyword (applied to 8-K full-text search and local Form D matching).",
                    "default": "",
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional OR-matched keywords across entity names, industries, and filing descriptions.",
                },
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of ['sec_form_d', 'sec_form_8k'].",
                },
                "states": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional US state filters (for example: ['CA', 'NY', 'TX']).",
                },
                "industries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional industry or SIC keywords (for example: ['Technology', 'Biotechnology']).",
                },
                "item_codes_8k": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional Form 8-K item codes (for example: ['1.01', '2.01', '5.02']).",
                },
                "min_funding_usd": {
                    "type": "number",
                    "description": "Minimum disclosed offering or amount sold in USD.",
                    "default": 0,
                },
                "exclude_pooled_funds": {
                    "type": "boolean",
                    "description": "Exclude VC/PE pooled investment funds from Form D results.",
                    "default": False,
                },
                "enrich_details": {
                    "type": "boolean",
                    "description": "Fetch Form D primary_doc.xml and SEC Submissions JSON metadata.",
                    "default": True,
                },
                "lookback_days": {
                    "type": "integer",
                    "description": "Lookback window in days (1-90).",
                    "default": 7,
                },
                "max_pages_per_source": {
                    "type": "integer",
                    "description": "Maximum EFTS index pages per source (1-5).",
                    "default": 1,
                },
                "max_enrichments": {
                    "type": "integer",
                    "description": "Maximum candidate filings to enrich via Form D XML / Submissions JSON.",
                    "default": 25,
                },
                "max_output_items": {
                    "type": "integer",
                    "description": "Maximum ranked signals to return (1-200).",
                    "default": 15,
                },
                "max_budget_usd": {
                    "type": "number",
                    "description": "Optional finite PPE budget cap in USD.",
                },
            },
        },
    },
    {
        "name": "get_funding_radar_brief",
        "description": (
            "Generate an executive Markdown B2B intelligence brief summarizing recent SEC Form D "
            "startup fundings and Form 8-K corporate expansion, M&A, and leadership triggers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "sources": {"type": "array", "items": {"type": "string"}},
                "states": {"type": "array", "items": {"type": "string"}},
                "industries": {"type": "array", "items": {"type": "string"}},
                "exclude_pooled_funds": {"type": "boolean", "default": False},
                "lookback_days": {"type": "integer", "default": 7},
                "max_output_items": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "list_supported_sources",
        "description": (
            "List official SEC EDGAR APIs supported by US Startup Funding Radar, "
            "including Form 8-K item decoder reference and zero-PII compliance policy."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "funding-radar://sources",
        "name": "Supported Official SEC EDGAR APIs",
        "description": "Official SEC EDGAR endpoints, Form 8-K item codes, and zero-PII policy.",
        "mimeType": "application/json",
    },
    {
        "uri": "funding-radar://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class FundingRadarMcpServer:
    """Stateless JSON-RPC 2.0 MCP server wrapping RadarEngine."""

    def __init__(self, engine: Optional[RadarEngine] = None) -> None:
        self._engine = engine or RadarEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single JSON-RPC 2.0 request object and return a response dict (or None for notifications)."""
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "us-startup-funding-radar-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        if tool_name == "list_supported_sources":
            payload = {"sources": get_supported_sources_catalog()}
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": payload,
                    "isError": False,
                },
            )

        if tool_name == "search_us_funding_signals":
            config = RadarConfig.from_input(arguments)
            result = self._engine.run(config)
            summary = result.to_summary_dict()
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(summary, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": summary,
                    "isError": False,
                },
            )

        if tool_name == "get_funding_radar_brief":
            config = RadarConfig.from_input(arguments)
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_brief}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_returned": result.total_returned,
                        "billing": result.billing,
                        "markdown_brief": result.markdown_brief,
                    },
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "funding-radar://sources":
            text = json.dumps(get_supported_sources_catalog(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        if uri == "funding-radar://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        """Serve newline-delimited JSON-RPC 2.0 MCP traffic over stdio."""
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def run_mcp_stdio(engine: Optional[RadarEngine] = None) -> int:
    server = FundingRadarMcpServer(engine=engine)
    server.serve_stdio()
    return 0
