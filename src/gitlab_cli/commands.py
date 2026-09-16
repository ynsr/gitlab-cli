"""All command implementations for gitlab-cli."""

import json
import sys

from gitlab_cli.config import load_config, save_config
from gitlab_cli.http import (
    gitlab_get,
    gitlab_post,
    gitlab_put,
    gitlab_delete,
    project_ref,
)
from gitlab_cli.format import fmt_date, state_badge, labels_text, truncate
from gitlab_cli.help_texts import print_help

CONFIG_PATH = __import__("gitlab_cli.config", fromlist=[""]).CONFIG_PATH


# -------------------------------------------------------------------
# Command: projects
# -------------------------------------------------------------------

def cmd_projects(cfg, limit=50, search=None, fmt="table"):
    """List accessible projects."""
    params = {"membership": True, "per_page": limit, "order_by": "last_activity_at"}
    if search:
        params["search"] = search
    data = gitlab_get(cfg, "projects", params)

    if not data:
        print("No projects found.")
        return
    if fmt == "json":
        print(json.dumps(data, indent=2))
        return

    print(f"\n{'ID':8} {'Path':45} {'Default branch':20}")
    print("-" * 75)
    for p in sorted(data, key=lambda x: x.get("path_with_namespace", "")):
        pid = p.get("id", "")
        path = p.get("path_with_namespace", "")
        branch = p.get("default_branch", "") or ""
        print(f"{pid:8} {path:45} {branch:20}")
    print(f"\n\033[1m{len(data)} projects\033[0m")


# -------------------------------------------------------------------
# Command: search
# -------------------------------------------------------------------

def cmd_search(cfg, params, limit=20, page=1, fmt="table"):
    """Search issues across accessible projects. fmt: table|json."""
    search_params = dict(params)
    search_params["per_page"] = limit
    search_params["page"] = page
    data = gitlab_get(cfg, "issues", search_params)

    if not data:
        print("No issues found.")
        return
    if fmt == "json":
        print(json.dumps(data, indent=2))
        return

    print(f"\n\033[1mTotal shown: {len(data)} issues\033[0m\n")
    for iss in data:
        iid = iss.get("iid", "")
        project = iss.get("project_id", "")
        ref = (iss.get("references") or {}).get("full", "")
        title = (iss.get("title") or "")[:70]
        state = iss.get("state", "")
        labels = iss.get("labels", [])
        author = (iss.get("author") or {}).get("username", "")
        created = fmt_date(iss.get("created_at", ""))
        print(f"  \033[1m{ref}\033[0m  {state_badge(state):12} {labels_text(labels)}")
        print(f"       {title}")
        print(f"       \033[38;5;244m{author} \u2014 {created}\033[0m")
        print()


# -------------------------------------------------------------------
# Command: issue (+ sub-commands)
# -------------------------------------------------------------------

def cmd_issue(cfg, project, iid):
    """Show issue detail with the latest comment."""
    data = gitlab_get(cfg, f"projects/{project_ref(project)}/issues/{iid}")

    print(f"\n\033[1m{'='*60}\033[0m")
    print(f"  \033[1m#{data.get('iid', '')}\033[0m  {data.get('title', '')}")
    print(f"\033[1m{'='*60}\033[0m")

    state = data.get("state", "")
    author = (data.get("author") or {}).get("username", "")
    assignees = data.get("assignees", [])
    assignee = ", ".join(a.get("username", "") for a in assignees) or "Unassigned"
    labels = data.get("labels", [])
    created = fmt_date(data.get("created_at", ""))
    updated = fmt_date(data.get("updated_at", ""))

    print(f"  State:     {state_badge(state):12}  Labels: {labels_text(labels)}")
    print(f"  Project:   {data.get('web_url', '')}")
    print(f"  Author:    {author}")
    print(f"  Assignee:  {assignee}")
    print(f"  Created:   {created}")
    print(f"  Updated:   {updated}")

    desc = data.get("description")
    if desc:
        print(f"\n  \033[1mDescription:\033[0m")
        for line in desc.strip().split("\n"):
            print(f"    {line}")

    # Latest comment only (fetch via notes API, last item)
    notes_data = gitlab_get(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}/notes",
        {"per_page": 50, "sort": "asc"},
    )
    comments = [n for n in notes_data if not n.get("system")]
    if comments:
        latest = comments[-1]
        author_c = (latest.get("author") or {}).get("username", "")
        created_c = fmt_date(latest.get("created_at", ""))
        body = latest.get("body", "") or ""
        print(f"\n  \033[1mLatest comment \u2014 {author_c} ({created_c}):\033[0m")
        print(f"    {truncate(body, 300)}")
        if len(comments) > 1:
            print(f"    \033[38;5;244m(+ {len(comments) - 1} more \u2014 use 'issue {project} {iid} comments' to see all)\033[0m")
    print()


def cmd_issue_comments(cfg, project, iid, limit=5, page=1, desc=False, fmt="table"):
    """Paginated comment list with truncated text."""
    # GitLab notes API pages by note id; we fetch a window and filter system ones.
    per_page = max(limit, 50)
    page_num = max(1, page)
    start_index = (page_num - 1) * limit
    data = gitlab_get(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}/notes",
        {"per_page": per_page, "page": 1, "sort": "asc"},
    )
    comments = [n for n in data if not n.get("system")]
    window = comments[start_index:start_index + limit]

    if not window:
        print("No comments found.")
        return
    if fmt == "json":
        print(json.dumps(window, indent=2))
        return

    # Sort: most recent last unless --desc
    if desc:
        window = list(reversed(window))

    print(f"\n\033[1mComments for {project}#{iid}\033[0m (showing page {page_num})")
    print()
    for c in window:
        author = (c.get("author") or {}).get("username", "")
        created_c = fmt_date(c.get("created_at", ""))
        nid = c.get("id", "")
        body = c.get("body", "") or ""
        print(f"  \033[1m#{nid}\033[0m  \033[38;5;244m{author} \u2014 {created_c}\033[0m")
        print(f"       {truncate(body)}")
        print()


def cmd_issue_comment(cfg, project, iid, comment_id, fmt="table"):
    """Show full detail for a single comment."""
    data = gitlab_get(cfg, f"projects/{project_ref(project)}/issues/{iid}/notes/{comment_id}")
    author = (data.get("author") or {}).get("username", "")
    created_c = fmt_date(data.get("created_at", ""))
    updated_c = fmt_date(data.get("updated_at", ""))
    body = data.get("body", "") or ""

    if fmt == "json":
        print(json.dumps(data, indent=2))
        return

    print(f"\n\033[1mComment #{data.get('id', '')} on {project}#{iid}\033[0m")
    print(f"  \033[38;5;244mAuthor:   {author}\033[0m")
    print(f"  \033[38;5;244mCreated:  {created_c}\033[0m")
    print(f"  \033[38;5;244mUpdated:  {updated_c}\033[0m")
    print(f"\n  \033[1mBody:\033[0m")
    for line in body.strip().split("\n"):
        print(f"    {line}")
    print()


def cmd_issue_add_comment(cfg, project, iid, body_text):
    """Add a comment to an issue."""
    if not body_text:
        # Read from stdin until EOF
        print("Enter comment body (Ctrl+D when done):", file=sys.stderr)
        body_text = sys.stdin.read().strip()
        if not body_text:
            print("Error: comment body is empty.", file=sys.stderr)
            sys.exit(1)

    data = gitlab_post(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}/notes",
        {"body": body_text},
    )
    nid = data.get("id", "?")
    created_c = fmt_date(data.get("created_at", ""))
    print(f"\n\033[1mComment #{nid} added to {project}#{iid}\033[0m")
    print(f"  \033[38;5;244mCreated: {created_c}\033[0m")
    print()


# -------------------------------------------------------------------
# Command: create issue
# -------------------------------------------------------------------

def _resolve_assignee_ids(cfg, assignee):
    """Resolve a username to a GitLab user id list. Empty string => unassigned ([])."""
    if not assignee:
        return []
    users = gitlab_get(cfg, "users", {"username": assignee})
    if not users:
        print(f"Error: user '{assignee}' not found.", file=sys.stderr)
        sys.exit(1)
    return [users[0]["id"]]


def cmd_create_issue(cfg, project, summary, description=None, assignee=None, fmt="table"):
    """Create a new issue in a project. Returns the created issue dict."""
    payload = {"title": summary}
    if description is not None and description.strip():
        payload["description"] = description
    if assignee is not None and assignee.strip():
        payload["assignee_ids"] = _resolve_assignee_ids(cfg, assignee)

    data = gitlab_post(cfg, f"projects/{project_ref(project)}/issues", payload)
    iid = data.get("iid", "?")
    if fmt == "json":
        print(json.dumps(data, indent=2))
        return data
    print(f"\n\033[1mCreated issue #{iid} in {project}\033[0m")
    print(f"  {data.get('web_url', '')}")
    return data


# -------------------------------------------------------------------
# Command: issue close / reopen (update state)
# -------------------------------------------------------------------

def cmd_issue_update_state(cfg, project, iid, state):
    """Close or reopen an issue. state: close|reopen."""
    if state not in ("close", "reopen"):
        print(f"Error: unknown state '{state}'. Use 'close' or 'reopen'.", file=sys.stderr)
        sys.exit(1)
    result = gitlab_put(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}",
        {"state_event": state},
    )
    print(f"\n\033[1mIssue {project}#{iid} {state}d\033[0m")
    return result


# -------------------------------------------------------------------
# Command: issue update (general field update)
# -------------------------------------------------------------------

def cmd_issue_update(cfg, project, iid, summary=None, description=None, assignee=None):
    """Update editable fields of an issue (summary/description/assignee)."""
    payload = {}
    if summary is not None:
        payload["title"] = summary
    if description is not None:
        payload["description"] = description
    if assignee is not None:
        payload["assignee_ids"] = _resolve_assignee_ids(cfg, assignee)

    if not payload:
        print("Error: nothing to update. Use --summary, --description, or --assignee.", file=sys.stderr)
        sys.exit(1)

    result = gitlab_put(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}",
        payload,
    )
    changed = ", ".join(payload.keys())
    print(f"\n\033[1mUpdated {project}#{iid}: {changed}\033[0m")
    return result

# -------------------------------------------------------------------
# Command: issue edit-comment
# -------------------------------------------------------------------

def cmd_issue_update_comment(cfg, project, iid, comment_id, body_text, yes=False, dry_run=False):
    """Update/replace the body of an existing comment.

    Destructive (overwrites the comment body): requires --yes to execute;
    --dry-run previews the change without touching the API.
    """
    if not body_text:
        print("Error: comment body is empty.", file=sys.stderr)
        sys.exit(1)

    if dry_run:
        preview = body_text if len(body_text) <= 200 else body_text[:200] + "…"
        print(f"DRY-RUN: would PUT {project}#{iid} comment #{comment_id} with body: {preview}")
        return
    if not yes:
        print("Error: editing a comment overwrites its body — re-run with --yes to confirm, or --dry-run to preview.", file=sys.stderr)
        sys.exit(1)

    data = gitlab_put(
        cfg,
        f"projects/{project_ref(project)}/issues/{iid}/notes/{comment_id}",
        {"body": body_text},
    )
    print(f"\n\033[1mComment #{comment_id} updated on {project}#{iid}\033[0m")
    return data

# -------------------------------------------------------------------
# Command: issue delete
# -------------------------------------------------------------------

def cmd_issue_delete(cfg, project, iid, yes=False, dry_run=False):
    """Delete an issue permanently.

    Destructive and irreversible: requires --yes to execute; --dry-run
    previews the call without touching the API.
    """
    if dry_run:
        print(f"DRY-RUN: would DELETE /api/v4/projects/{project_ref(project)}/issues/{iid} (issue {project}#{iid} removed permanently)")
        return
    if not yes:
        print("Error: deleting an issue is permanent — re-run with --yes to confirm, or --dry-run to preview.", file=sys.stderr)
        sys.exit(1)
    gitlab_delete(cfg, f"projects/{project_ref(project)}/issues/{iid}")
    print(f"\n\033[1mIssue {project}#{iid} deleted\033[0m")

# -------------------------------------------------------------------
# Command: setup
# -------------------------------------------------------------------

def cmd_setup(cfg):
    """Configure GitLab credentials interactively."""
    default_url = cfg.get("url", "https://git.jibit.cloud")
    url = input(f"GitLab URL [{default_url}]: ").strip() or default_url
    token = input("API Token: ").strip() or cfg.get("token", "")
    if not token:
        print("Error: API token is required.", file=sys.stderr)
        sys.exit(1)
    save_config(url, token)
    print("Env override: GITLAB_URL, GITLAB_API_KEY")