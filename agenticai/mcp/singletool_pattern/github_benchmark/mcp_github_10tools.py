import base64
import json
import os
from typing import Any
import httpx
from fastmcp import FastMCP

mcp = FastMCP("GitHub-10Tools-MCP")

API_BASE = "https://api.github.com"


def _headers() -> dict[str, str]:
    h = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "fastmcp-github-benchmark",
    }
    token = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        r = client.get(f"{API_BASE}{path}", headers=_headers(), params=params)
        if r.status_code >= 400:
            return {"error": f"HTTP {r.status_code}: {r.text[:200]}"}
        return r.json()


@mcp.tool()
def get_repo(owner: str, repo: str) -> str:
    """Get core GitHub repository metadata (stars, forks, open issues, default branch, license)."""
    d = _get(f"/repos/{owner}/{repo}")
    if "error" in d:
        return json.dumps(d)
    return json.dumps(
        {
            "full_name": d.get("full_name"),
            "description": d.get("description"),
            "stars": d.get("stargazers_count"),
            "forks": d.get("forks_count"),
            "open_issues": d.get("open_issues_count"),
            "default_branch": d.get("default_branch"),
            "license": (d.get("license") or {}).get("spdx_id"),
            "updated_at": d.get("updated_at"),
        },
        indent=2,
    )


@mcp.tool()
def get_languages(owner: str, repo: str) -> str:
    """Get programming languages and byte counts for a repository."""
    return json.dumps(_get(f"/repos/{owner}/{repo}/languages"), indent=2)


@mcp.tool()
def list_branches(owner: str, repo: str, limit: int = 5) -> str:
    """List repository branch names."""
    d = _get(f"/repos/{owner}/{repo}/branches", {"per_page": limit})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    return json.dumps([b.get("name") for b in d[:limit]], indent=2)


@mcp.tool()
def list_tags(owner: str, repo: str, limit: int = 5) -> str:
    """List recent repository tags."""
    d = _get(f"/repos/{owner}/{repo}/tags", {"per_page": limit})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    return json.dumps([t.get("name") for t in d[:limit]], indent=2)


@mcp.tool()
def get_latest_release(owner: str, repo: str) -> str:
    """Get the latest published GitHub release tag, name, and publish date."""
    d = _get(f"/repos/{owner}/{repo}/releases/latest")
    if "error" in d:
        return json.dumps(d)
    return json.dumps(
        {
            "tag_name": d.get("tag_name"),
            "name": d.get("name"),
            "published_at": d.get("published_at"),
            "author": (d.get("author") or {}).get("login"),
        },
        indent=2,
    )


@mcp.tool()
def list_commits(owner: str, repo: str, limit: int = 5) -> str:
    """List the most recent commits (sha, author, date, first line of message)."""
    d = _get(f"/repos/{owner}/{repo}/commits", {"per_page": limit})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    out = [
        {
            "sha": (c.get("sha") or "")[:7],
            "author": ((c.get("commit") or {}).get("author") or {}).get("name"),
            "date": ((c.get("commit") or {}).get("author") or {}).get("date"),
            "message": ((c.get("commit") or {}).get("message") or "").splitlines()[0][:100],
        }
        for c in d[:limit]
    ]
    return json.dumps(out, indent=2)


@mcp.tool()
def list_issues(owner: str, repo: str, state: str = "open", limit: int = 5) -> str:
    """List repository issues (excluding pull requests)."""
    d = _get(f"/repos/{owner}/{repo}/issues", {"state": state, "per_page": limit * 2})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    issues = [i for i in d if "pull_request" not in i][:limit]
    out = [
        {
            "number": i.get("number"),
            "title": (i.get("title") or "")[:100],
            "state": i.get("state"),
            "author": (i.get("user") or {}).get("login"),
            "comments": i.get("comments"),
        }
        for i in issues
    ]
    return json.dumps(out, indent=2)


@mcp.tool()
def list_pull_requests(owner: str, repo: str, state: str = "open", limit: int = 5) -> str:
    """List repository pull requests."""
    d = _get(f"/repos/{owner}/{repo}/pulls", {"state": state, "per_page": limit})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    out = [
        {
            "number": p.get("number"),
            "title": (p.get("title") or "")[:100],
            "state": p.get("state"),
            "author": (p.get("user") or {}).get("login"),
        }
        for p in d[:limit]
    ]
    return json.dumps(out, indent=2)


@mcp.tool()
def get_contributors(owner: str, repo: str, limit: int = 5) -> str:
    """List top contributors by commit count."""
    d = _get(f"/repos/{owner}/{repo}/contributors", {"per_page": limit})
    if isinstance(d, dict) and "error" in d:
        return json.dumps(d)
    out = [{"login": c.get("login"), "contributions": c.get("contributions")} for c in d[:limit]]
    return json.dumps(out, indent=2)


@mcp.tool()
def get_readme_snippet(owner: str, repo: str, max_chars: int = 500) -> str:
    """Fetch the beginning of the repository README."""
    d = _get(f"/repos/{owner}/{repo}/readme")
    if "error" in d:
        return json.dumps(d)
    content = base64.b64decode(d.get("content", "")).decode("utf-8", errors="ignore")
    return json.dumps({"snippet": content[:max_chars]}, indent=2)


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8041)
