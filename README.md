# PRnews_MCP

A [Model Context Protocol (MCP)](https://code.claude.com/docs/en/mcp) server that gives Claude Code access to **PR Newswire** press releases in real time via their public RSS feed.

## What it does

Exposes 4 tools to Claude Code:

| Tool | Description |
|---|---|
| `search_releases` | Search by keyword, company, industry, or subject code |
| `get_latest_releases` | Get the most recent releases, with optional filters |
| `list_industries` | List all subject/industry codes (PHM, BTY, CLI, FDA…) |
| `get_release_content` | Fetch the full text of a specific release by URL |

### Example prompts once installed

- *"Search PR Newswire for recent tirzepatide announcements"*
- *"What pharma press releases came out today?"*
- *"Get the latest clinical trial news from PR Newswire"*
- *"Find press releases from Novo Nordisk this week"*

---

## Requirements

- Python 3.6+ (uses only standard library — no pip install needed)
- Claude Code CLI (`claude`)

---

## Installation

### 1. Clone the repo

```bash
git clone https://github.com/ranlilly/PRnews_MCP.git
cd PRnews_MCP
```

### 2. Register with Claude Code

```bash
claude mcp add --scope user prnewswire -- python3 /path/to/PRnews_MCP/server.py
```

Replace `/path/to/PRnews_MCP/` with the actual path where you cloned the repo.

**Example on Linux/Mac:**
```bash
claude mcp add --scope user prnewswire -- python3 ~/PRnews_MCP/server.py
```

### 3. Restart Claude Code

Exit and reopen Claude Code. The `prnewswire` server will now be available in all projects.

### 4. Verify

In Claude Code, run `/mcp` — you should see `prnewswire` listed.

---

## Usage examples

```
Search for FDA approvals:
  → search_releases(keyword="FDA approved", max_results=10)

Get latest pharma news:
  → get_latest_releases(subject="PHM", max_results=5)

Find a specific company:
  → search_releases(company="Novo Nordisk", max_results=10)

Read full release:
  → get_release_content(url="https://www.prnewswire.com/news-releases/...")
```

---

## Subject codes (for filtering)

| Code | Topic |
|---|---|
| PHM | Pharmaceuticals |
| BTY | Biotechnology |
| CLI | Clinical Trials & Drug Discovery |
| FDA | FDA Approvals |
| MTC | Medical Devices & Equipment |
| HEA | Health & Wellness |
| RES | Research & Development |
| MAA | Mergers, Acquisitions & Alliances |
| FIN | Financial Results |

---

## Data source

PR Newswire public RSS feed — `https://www.prnewswire.com/rss/news-releases-list.rss`

No API key required. Data is public and updated in real time.

---

## Author

Built by [@ranlilly](https://github.com/ranlilly) using Claude Code.
