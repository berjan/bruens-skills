#!/usr/bin/env python3
"""
Standalone Sentry CLI — list, inspect, and resolve issues.

Usage:
    python sentry.py                          # List unresolved issues
    python sentry.py --issue 31               # Show stacktrace for issue
    python sentry.py --resolve 31             # Resolve with auto commit info
    python sentry.py --resolve 31 --comment "Won't fix"
    python sentry.py --resolved               # List resolved issues
    python sentry.py --project myproject      # Use different project
    python sentry.py --limit 20              # Show more issues

Environment variables (or .env file in current directory):
    SENTRY_BASE_URL   Sentry API base URL (e.g. https://sentry.io/api/0)
    SENTRY_ORG        Sentry organization slug
    SENTRY_PROJECT    Default project slug
    SENTRY_TOKEN      Sentry API auth token
    SENTRY_PROXY_TOKEN  Optional proxy authorization token
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def load_env():
    """Load variables from .env files (project root, then fallback paths)."""
    env_files = [
        Path.cwd() / ".env",
        Path.home() / "workspace" / "skill-dev-bruens-it" / ".env",
    ]
    for env_file in env_files:
        try:
            content = env_file.read_text()
        except (FileNotFoundError, PermissionError):
            continue
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if key and value and key not in os.environ:
                os.environ[key] = value


def get_config():
    """Get Sentry configuration from environment."""
    load_env()
    return {
        "base_url": os.environ.get("SENTRY_BASE_URL", "").rstrip("/"),
        "org": os.environ.get("SENTRY_ORG", "sentry"),
        "project": os.environ.get("SENTRY_PROJECT", ""),
        "token": os.environ.get("SENTRY_TOKEN") or os.environ.get("SENTRY_API_TOKEN", ""),
        "proxy_token": os.environ.get("SENTRY_PROXY_TOKEN") or os.environ.get("DEV_BRUENS_TOKEN", ""),
    }


def api_request(config, path, method="GET", data=None):
    """Make authenticated request to Sentry API."""
    url = f"{config['base_url']}{path}"
    body = json.dumps(data).encode() if data else None
    req = Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {config['token']}")
    if config["proxy_token"]:
        req.add_header("X-Proxy-Authorization", f"Bearer {config['proxy_token']}")
    if data:
        req.add_header("Content-Type", "application/json")
    with urlopen(req) as resp:
        return json.loads(resp.read())


def get_git_info():
    """Get current commit hash, message, and URL."""
    try:
        log_output = subprocess.check_output(
            ["git", "log", "-1", "--format=%H%n%s"], text=True
        ).strip()
        commit, msg = log_output.split("\n", 1)
        remote = subprocess.check_output(
            ["git", "config", "--get", "remote.origin.url"], text=True
        ).strip()
        if remote.startswith("git@"):
            remote = remote.replace(":", "/").replace("git@", "https://")
        remote = remote.removesuffix(".git")
        return commit, msg, f"{remote}/commit/{commit}"
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None, None, None


def list_issues(config, project, limit, resolved=False):
    """List Sentry issues."""
    status = "is:resolved" if resolved else "is:unresolved"
    issues = api_request(
        config,
        f"/projects/{config['org']}/{project}/issues/"
        f"?query={status}&sort=date&limit={limit}",
    )

    if not issues:
        print("No issues found.")
        return

    print(f"\n{'=' * 80}")
    print(f" Sentry \u2014 {project} \u2014 {status}  ({len(issues)} issues)")
    print(f"{'=' * 80}")

    for issue in issues:
        level = issue["level"].upper()
        print(f"  [{level:^7}]  {issue['title']}")
        print(
            f"            Events: {issue['count']}  |  "
            f"Users: {issue.get('userCount', '?')}  |  "
            f"Last: {issue['lastSeen'][:10]}"
        )
        print(
            f"            ID: {issue['id']}  "
            f"(run: sentry.py --issue {issue['id']})"
        )
        print()


def show_issue(config, issue_id):
    """Show issue detail with stacktrace."""
    issue = api_request(config, f"/issues/{issue_id}/")
    print(f"\n{'=' * 80}")
    print(f" {issue['title']}")
    print(
        f" Level: {issue['level']}  |  Events: {issue['count']}  |  "
        f"First: {issue['firstSeen'][:10]}  |  Last: {issue['lastSeen'][:10]}"
    )
    print(f"{'=' * 80}")

    try:
        event = api_request(config, f"/issues/{issue_id}/events/latest/")
    except HTTPError:
        print("  Could not fetch event details.")
        return

    for entry in event.get("entries", []):
        if entry["type"] != "exception":
            continue
        for val in entry["data"]["values"]:
            print(f"  {val['type']}: {val.get('value', '')}\n")

            frames = val.get("stacktrace", {}).get("frames", [])
            for frame in frames:
                abs_path = frame.get("absPath") or ""
                func = frame.get("function", "?")
                line_no = frame.get("lineNo", "?")
                in_app = frame.get("inApp", False)

                prefix = "  \u2192 " if in_app else "    "
                print(f"{prefix}{abs_path}:{line_no}  [{func}]")

                for ctx_line in frame.get("context") or []:
                    marker = ">>>" if ctx_line[0] == line_no else "   "
                    print(f"      {marker} {ctx_line[0]:>4} | {ctx_line[1]}")

                if frame.get("context"):
                    print()


def resolve_issue(config, issue_id, custom_comment=None):
    """Resolve an issue with a comment."""
    issue = api_request(config, f"/issues/{issue_id}/")
    print(f"\n  Resolving: {issue['title']}")

    commit_hash, commit_msg, commit_url = get_git_info()
    if custom_comment:
        comment_text = custom_comment
    elif commit_hash:
        comment_text = (
            f"Fixed in [{commit_hash[:8]}]({commit_url})\n\n"
            f"> {commit_msg}"
        )
    else:
        comment_text = "Resolved via CLI"

    api_request(
        config,
        f"/issues/{issue_id}/comments/",
        method="POST",
        data={"text": comment_text},
    )

    api_request(
        config,
        f"/issues/{issue_id}/",
        method="PUT",
        data={"status": "resolved"},
    )

    print(f"  Resolved issue {issue_id}")
    print(f"  Comment: {comment_text}")


def check_setup(config):
    """Check config and print setup instructions if incomplete."""
    missing = []
    if not config["base_url"]:
        missing.append("SENTRY_BASE_URL")
    if not config["token"]:
        missing.append("SENTRY_TOKEN")

    if not missing:
        return True

    print("Sentry CLI is not configured yet.\n")
    print("Missing environment variables:")
    for var in missing:
        print(f"  - {var}")

    print("\nAdd these to a .env file in your project root:\n")
    print("  SENTRY_BASE_URL=https://sentry.example.com/api/0")
    print("  SENTRY_ORG=my-org")
    print("  SENTRY_PROJECT=my-project")
    print("  SENTRY_TOKEN=your-auth-token")
    print("  SENTRY_PROXY_TOKEN=optional-proxy-token")

    print("\nHow to get a Sentry auth token:")
    print("  1. Log in to your Sentry instance")
    print("  2. Go to Settings > Auth Tokens (or /settings/auth-tokens/)")
    print("  3. Create a new token with project:read, project:write, and event:read scopes")

    print("\nIf your Sentry instance is behind an auth proxy,")
    print("set SENTRY_PROXY_TOKEN to the proxy authorization token.")
    return False


def main():
    config = get_config()

    if not check_setup(config):
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Sentry CLI")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--issue", type=int, default=None, help="Show issue detail")
    parser.add_argument("--project", type=str, default=None, help="Project slug")
    parser.add_argument("--resolved", action="store_true", help="Show resolved issues")
    parser.add_argument("--resolve", type=int, default=None, metavar="ID", help="Resolve an issue")
    parser.add_argument("--comment", type=str, default=None, help="Custom resolve comment")
    args = parser.parse_args()

    try:
        if args.resolve is not None:
            resolve_issue(config, args.resolve, args.comment)
        elif args.issue is not None:
            show_issue(config, args.issue)
        else:
            project = args.project or config["project"]
            if not project:
                print("Error: No project specified. Use --project or set SENTRY_PROJECT", file=sys.stderr)
                sys.exit(1)
            list_issues(config, project, args.limit, args.resolved)
    except HTTPError as e:
        print(f"Sentry API error: {e.code} {e.reason}", file=sys.stderr)
        sys.exit(1)
    except URLError as e:
        print(f"Connection error: {e.reason}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
