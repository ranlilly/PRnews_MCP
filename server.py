#!/usr/bin/env python3
"""
PR Newswire MCP Server
Provides Claude Code tools to search and read PR Newswire press releases via RSS.

Usage (stdio transport — runs locally):
  claude mcp add --scope user prnewswire -- python3 /home/c235280/prnewswire_mcp/server.py

Tools exposed:
  - search_releases(keyword, industry, subject, company, max_results)
  - get_latest_releases(industry, subject, max_results)
  - list_industries()
  - get_release_content(url)
"""

import sys
import json
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# ── Constants ──────────────────────────────────────────────────────────────────

BASE_RSS = "https://www.prnewswire.com/rss/news-releases-list.rss"
USER_AGENT = "Mozilla/5.0 (compatible; PRNewswire-MCP/1.0)"

# Known subject codes (pharma-relevant ones highlighted)
SUBJECT_CODES = {
    "PHM": "Pharmaceuticals",
    "BTY": "Biotechnology",
    "MTC": "Medical Devices & Equipment",
    "HEA": "Health & Wellness",
    "CLI": "Clinical Trials & Drug Discovery",
    "FDA": "FDA Approvals",
    "RES": "Research & Development",
    "FIN": "Financial Results",
    "MAA": "Mergers, Acquisitions & Alliances",
    "PFP": "Product / Financial Performance",
    "NEW": "New Products & Services",
    "AGM": "Annual General Meetings",
    "CON": "Contracts",
    "LAW": "Legal / Litigation",
}

# Known industry codes — matched against prn:industry tag in feed items
INDUSTRY_CODES = {
    "BIO": "Biotechnology",
    "PHR": "Pharmaceutical",
    "MED": "Medical",
    "HEA": "Health",
    "FIN": "Banking & Financial Services",
    "TEC": "Technology",
    "ENE": "Energy",
    "MFG": "Manufacturing",
    "RET": "Retail",
    "ENT": "Entertainment & Media",
}

# Subject → keywords for client-side filtering (PR Newswire ignores URL params)
SUBJECT_KEYWORDS = {
    "PHM": ["pharma", "drug", "medicine", "therapeutic", "compound", "molecule",
            "dosage", "prescription", "biopharmaceutical"],
    "BTY": ["biotech", "biotechnology", "biologics", "gene therapy", "cell therapy",
            "monoclonal", "antibody", "mRNA", "genomic"],
    "CLI": ["clinical trial", "phase 1", "phase 2", "phase 3", "phase i", "phase ii",
            "phase iii", "randomized", "placebo", "endpoint", "efficacy", "cohort",
            "investigational", "IND", "NDA", "BLA"],
    "FDA": ["FDA", "approval", "approved", "NDA", "BLA", "ANDA", "510(k)", "clearance",
            "label", "indication", "breakthrough therapy", "fast track", "PDUFA"],
    "BTY": ["biotech", "biologics", "gene", "cell therapy", "mRNA"],
    "MAA": ["merger", "acquisition", "acquire", "partnership", "collaboration",
            "license", "agreement", "deal", "joint venture"],
    "RES": ["research", "discovery", "preclinical", "in vitro", "in vivo",
            "data", "results", "study", "findings"],
}

# Industry → string patterns matched against prn:industry field
INDUSTRY_PATTERNS = {
    "PHR": ["pharmaceutical", "pharma"],
    "BIO": ["biotech", "biotechnology"],
    "MED": ["medical", "health", "healthcare", "hospital"],
    "HEA": ["health", "wellness"],
    "FIN": ["banking", "financial", "investment", "capital"],
    "TEC": ["technology", "software", "computer", "electronics"],
}

# ── RSS helpers ────────────────────────────────────────────────────────────────

NS = {
    "prn":   "http://www.prnewswire.com/ns/0.1/#",
    "dc":    "http://purl.org/dc/elements/1.1/",
    "media": "http://search.yahoo.com/mrss/",
}


def _fetch_url(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _strip_html(raw: str) -> str:
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_item(item) -> dict:
    title    = item.findtext("title", "").strip()
    link     = item.findtext("link", "").strip()
    pub_raw  = item.findtext("pubDate", "")
    industry = item.findtext("prn:industry", "", NS).strip()
    subject  = item.findtext("prn:subject", "", NS).strip()
    company  = item.findtext("dc:contributor", "", NS).strip()
    desc_raw = item.findtext("description", "")
    desc     = _strip_html(desc_raw)[:400]

    pub_iso = ""
    try:
        dt = parsedate_to_datetime(pub_raw)
        pub_iso = dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        pub_iso = pub_raw

    return {
        "title":    title,
        "company":  company,
        "industry": industry,
        "subject":  subject,
        "published": pub_iso,
        "summary":  desc,
        "url":      link,
    }


def _fetch_feed(page_size=100):
    url = f"{BASE_RSS}?pagesize={page_size}"
    data = _fetch_url(url)
    root = ET.fromstring(data)
    return [_parse_item(it) for it in root.findall(".//item")]


def _filter_by_subject(items, subject_code):
    if not subject_code:
        return items
    code = subject_code.upper()
    patterns = SUBJECT_KEYWORDS.get(code, [code.lower()])
    result = []
    for item in items:
        text = (item["title"] + " " + item["summary"] + " " +
                item["industry"] + " " + item["subject"]).lower()
        if any(p.lower() in text for p in patterns):
            result.append(item)
    return result


def _filter_by_industry(items, industry_code):
    if not industry_code:
        return items
    code = industry_code.upper()
    patterns = INDUSTRY_PATTERNS.get(code, [industry_code.lower()])
    result = []
    for item in items:
        ind = item["industry"].lower()
        if any(p.lower() in ind for p in patterns):
            result.append(item)
    return result


def _keyword_match(item: dict, keyword: str) -> bool:
    kw = keyword.lower()
    return (
        kw in item["title"].lower()
        or kw in item["summary"].lower()
        or kw in item["company"].lower()
        or kw in item["industry"].lower()
        or kw in item["subject"].lower()
    )


# ── Tool implementations ───────────────────────────────────────────────────────

def tool_search_releases(args: dict) -> str:
    keyword     = args.get("keyword", "").strip()
    industry    = args.get("industry", "").strip()
    subject     = args.get("subject", "").strip()
    company     = args.get("company", "").strip()
    max_results = int(args.get("max_results", 10))

    items = _fetch_feed(page_size=100)
    items = _filter_by_subject(items, subject)
    items = _filter_by_industry(items, industry)

    if keyword:
        items = [i for i in items if _keyword_match(i, keyword)]
    if company:
        items = [i for i in items if company.lower() in i["company"].lower()]

    items = items[:max_results]

    if not items:
        return json.dumps({"count": 0, "results": [],
                           "message": "No releases matched your filters. Try broader terms or remove filters."})

    return json.dumps({
        "count":   len(items),
        "filters": {"keyword": keyword, "industry": industry,
                    "subject": subject, "company": company},
        "results": items
    }, indent=2)


def tool_get_latest_releases(args: dict) -> str:
    industry    = args.get("industry", "").strip()
    subject     = args.get("subject", "").strip()
    max_results = int(args.get("max_results", 10))

    items = _fetch_feed(page_size=100)
    items = _filter_by_subject(items, subject)
    items = _filter_by_industry(items, industry)
    items = items[:max_results]

    return json.dumps({
        "count":   len(items),
        "filters": {"industry": industry, "subject": subject},
        "results": items
    }, indent=2)


def tool_list_industries(args: dict) -> str:
    return json.dumps({
        "subject_codes": SUBJECT_CODES,
        "industry_codes": INDUSTRY_CODES,
        "tip": (
            "Pass a subject_code (e.g. 'PHM') to search_releases or get_latest_releases "
            "to filter by topic. industry_code filters by industry sector."
        )
    }, indent=2)


def tool_get_release_content(args: dict) -> str:
    url = args.get("url", "").strip()
    if not url or "prnewswire.com" not in url:
        return json.dumps({"error": "Please provide a valid prnewswire.com URL."})

    try:
        data = _fetch_url(url)
        text = data.decode("utf-8", errors="replace")

        # Extract headline
        headline = ""
        m = re.search(r'<h1[^>]*class="[^"]*release-headline[^"]*"[^>]*>(.*?)</h1>',
                      text, re.S)
        if not m:
            m = re.search(r'<h1[^>]*>(.*?)</h1>', text, re.S)
        if m:
            headline = _strip_html(m.group(1))

        # Extract body
        body = ""
        m2 = re.search(
            r'<section[^>]*class="[^"]*release-body[^"]*"[^>]*>(.*?)</section>',
            text, re.S)
        if not m2:
            m2 = re.search(r'<div[^>]*class="[^"]*release-body[^"]*"[^>]*>(.*?)</div>',
                           text, re.S)
        if m2:
            body = _strip_html(m2.group(1))[:3000]

        if not headline and not body:
            return json.dumps({"error": "Could not extract content. The page may require JS.",
                               "url": url})

        return json.dumps({
            "url":      url,
            "headline": headline,
            "content":  body,
        }, indent=2)

    except Exception as e:
        return json.dumps({"error": str(e), "url": url})


# ── Tool registry ──────────────────────────────────────────────────────────────

TOOLS = {
    "search_releases": {
        "fn": tool_search_releases,
        "description": (
            "Search PR Newswire press releases by keyword, industry, subject, or company. "
            "Returns title, company, industry, subject, published date, summary, and URL. "
            "Use subject_codes from list_industries() to filter by topic (e.g. 'PHM' for pharma)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword":     {"type": "string", "description": "Keyword to search in title, summary, company, industry"},
                "industry":    {"type": "string", "description": "Industry code, e.g. 'PHR' for pharmaceutical. Use list_industries() to see all codes."},
                "subject":     {"type": "string", "description": "Subject code, e.g. 'PHM' for pharmaceuticals, 'CLI' for clinical trials. Use list_industries() to see all codes."},
                "company":     {"type": "string", "description": "Filter by company/contributor name"},
                "max_results": {"type": "integer", "description": "Max number of results to return (default 10, max 100)", "default": 10},
            },
        },
    },
    "get_latest_releases": {
        "fn": tool_get_latest_releases,
        "description": (
            "Get the most recent PR Newswire press releases, optionally filtered by industry or subject. "
            "Useful for monitoring what's been published recently in a sector."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "industry":    {"type": "string", "description": "Industry code filter, e.g. 'PHR'. Use list_industries() for options."},
                "subject":     {"type": "string", "description": "Subject code filter, e.g. 'PHM', 'BTY', 'FDA'. Use list_industries() for options."},
                "max_results": {"type": "integer", "description": "Number of releases to return (default 10)", "default": 10},
            },
        },
    },
    "list_industries": {
        "fn": tool_list_industries,
        "description": (
            "List all available subject codes and industry codes for filtering PR Newswire feeds. "
            "Use these codes in search_releases() or get_latest_releases()."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
    "get_release_content": {
        "fn": tool_get_release_content,
        "description": (
            "Fetch the full text content of a PR Newswire press release given its URL. "
            "Use this after search_releases() to read the complete text of an interesting release."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Full URL of the PR Newswire press release"},
            },
        },
    },
}

# ── MCP JSON-RPC protocol ──────────────────────────────────────────────────────

def send(obj: dict):
    line = json.dumps(obj)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def handle(msg: dict):
    method = msg.get("method", "")
    msg_id = msg.get("id")

    # Notifications (no id) — acknowledge silently
    if msg_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "prnewswire-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            }
        }

    if method == "tools/list":
        tools_list = []
        for name, spec in TOOLS.items():
            tools_list.append({
                "name":        name,
                "description": spec["description"],
                "inputSchema": spec["inputSchema"],
            })
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools_list}}

    if method == "tools/call":
        tool_name = msg.get("params", {}).get("name", "")
        tool_args = msg.get("params", {}).get("arguments", {})
        if tool_name not in TOOLS:
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"}
            }
        try:
            result_text = TOOLS[tool_name]["fn"](tool_args)
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "result": {"content": [{"type": "text", "text": result_text}]}
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "result": {"content": [{"type": "text", "text": json.dumps({"error": str(e)})}],
                           "isError": True}
            }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    return {
        "jsonrpc": "2.0", "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"}
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(msg)
        if response is not None:
            send(response)


if __name__ == "__main__":
    main()
