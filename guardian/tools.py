"""Tools the agents call. They read the ticket and the pull request, so the agents never have to guess."""
import json
import os
import re
from pathlib import Path

import requests
from google.adk.tools import ToolContext

TICKETS = Path(__file__).resolve().parent.parent / "tickets"
MAX_PATCH = 12_000  # characters per file, so one huge file can't fill the prompt


def ticket_from_title(title: str) -> str | None:
    """'DER-1/add-derivatives' -> 'DER-1'"""
    match = re.match(r"^(DER-\d+)/", title or "")
    return match.group(1) if match else None


def parse_description(adf: dict | None) -> str:
    """Turn Jira's document format into plain text."""
    lines = []
    for block in (adf or {}).get("content", []):
        text = " ".join(c["text"] for c in block.get("content", []) if c.get("type") == "text")
        if text:
            lines.append(text)
    return "\n".join(lines)


def load_ticket(ticket_id: str) -> dict:
    """Read a ticket from Jira when it's connected, otherwise from the tickets folder."""
    base = os.getenv("JIRA_BASE_URL")
    if base:
        base = base if base.startswith("http") else f"https://{base}"
        response = requests.get(
            f"{base}/rest/api/3/issue/{ticket_id}",
            auth=(os.environ["JIRA_USER_EMAIL"], os.environ["JIRA_API_TOKEN"]),
            headers={"Accept": "application/json"}, timeout=15,
        )
        response.raise_for_status()
        fields = response.json()["fields"]
        return {"id": ticket_id, "summary": fields["summary"], "description": parse_description(fields.get("description")),
                "status": fields["status"]["name"], "reporter": fields["reporter"]["displayName"]}
    path = TICKETS / f"{ticket_id}.json"
    if not path.is_file():
        raise LookupError(f"There is no ticket called {ticket_id}.")
    return json.loads(path.read_text(encoding="utf-8"))


def github(method: str, path: str, **kwargs) -> requests.Response:
    api = os.getenv("GITHUB_API_URL", "https://api.github.com")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(method, f"{api}/repos/{os.environ['GITHUB_REPOSITORY']}{path}", headers=headers, timeout=20, **kwargs)
    response.raise_for_status()
    return response


def load_pull(number: int) -> dict:
    pull = github("GET", f"/pulls/{number}").json()
    files, page = [], 1
    while True:
        batch = github("GET", f"/pulls/{number}/files", params={"per_page": 100, "page": page}).json()
        files += batch
        if len(batch) < 100:
            break
        page += 1
    return {"pr_number": number, "title": pull["title"], "files": [
        {"filename": f["filename"], "change": f["status"], "patch": (f.get("patch") or "(no text to show)")[:MAX_PATCH]} for f in files]}


def fetch_jira_ticket(tool_context: ToolContext) -> dict:
    """Get the ticket this pull request says it belongs to."""
    ticket = load_ticket(tool_context.state["ticket_id"])
    tool_context.state["ticket"] = ticket
    return ticket


def get_pr_files(tool_context: ToolContext) -> dict:
    """Get the pull request's title and every line it changes."""
    pull = load_pull(tool_context.state["pr_number"])
    tool_context.state["pull"] = pull
    return pull
