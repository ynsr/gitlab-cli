"""Live end-to-end test against a real GitLab server.

Requires:
  - GITLAB_API_KEY  (GitLab Personal Access Token)
  - GITLAB_URL      (defaults to https://git.jibit.cloud)
  - GITLAB_E2E_PROJECT (defaults to younes/nats-test)

The test creates a uniquely-named throwaway issue, exercises the full issue
lifecycle through gitlab_cli's real command functions (real HTTP), and cleans
up by deleting the issue afterwards.

Run with:
  uv run pytest -m e2e
"""

import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

pytestmark = pytest.mark.e2e

E2E_STATE = object()


def _cfg():
    from gitlab_cli.config import load_config
    cfg = load_config()
    if not cfg.get("token"):
        pytest.skip("GITLAB_API_KEY not set; skipping live e2e")
    return cfg


def _project():
    return os.environ.get("GITLAB_E2E_PROJECT", "younes/nats-test")


@pytest.fixture(scope="module")
def e2e_issue():
    """Create a throwaway issue for the e2e test; delete it afterwards."""
    from gitlab_cli.http import gitlab_post, gitlab_delete, project_ref

    cfg = _cfg()
    project = _project()
    title = f"gitlab-cli-e2e-{uuid.uuid4().hex[:8]}"
    created = gitlab_post(
        cfg,
        f"projects/{project_ref(project)}/issues",
        {"title": title, "description": "e2e initial description"},
    )
    iid = created["iid"]
    try:
        yield cfg, project, iid, title
    finally:
        # Cleanup: delete the issue (ignore errors)
        try:
            gitlab_delete(cfg, f"projects/{project_ref(project)}/issues/{iid}")
        except SystemExit:
            pass


def test_e2e_issue_lifecycle(capsys, e2e_issue):
    """Full lifecycle: read, comment, update, assign, close, reopen, edit comment."""
    from gitlab_cli.commands import (
        cmd_issue,
        cmd_issue_add_comment,
        cmd_issue_comments,
        cmd_issue_update_description,
        cmd_issue_assign,
        cmd_issue_update_state,
        cmd_issue_update_comment,
    )

    cfg, project, iid, title = e2e_issue

    # --- read detail ---
    cmd_issue(cfg, project, iid)
    out = capsys.readouterr().out
    assert title in out
    assert "e2e initial description" in out

    # --- add comment ---
    cmd_issue_add_comment(cfg, project, iid, "e2e comment body")
    out = capsys.readouterr().out
    assert "added" in out

    # --- list comments (should include ours) ---
    cmd_issue_comments(cfg, project, iid)
    out = capsys.readouterr().out
    assert "e2e comment body" in out

    # --- update description ---
    cmd_issue_update_description(cfg, project, iid, "e2e updated description")
    out = capsys.readouterr().out
    assert "Description updated" in out

    # --- assign to current user ---
    cmd_issue_assign(cfg, project, iid, "younes")
    out = capsys.readouterr().out
    assert "assigned to younes" in out

    # --- close ---
    result = cmd_issue_update_state(cfg, project, iid, "close")
    assert result["state"] == "closed"

    # --- reopen ---
    result = cmd_issue_update_state(cfg, project, iid, "reopen")
    assert result["state"] == "opened"

    # --- edit comment (find the note id from the earlier add) ---
    from gitlab_cli.http import gitlab_get, project_ref
    notes = gitlab_get(cfg, f"projects/{project_ref(project)}/issues/{iid}/notes")
    our_note = next(n for n in notes if n.get("body") == "e2e comment body")
    cmd_issue_update_comment(cfg, project, iid, str(our_note["id"]), "e2e edited comment")
    out = capsys.readouterr().out
    assert "updated" in out


def test_e2e_search_finds_issue(capsys, e2e_issue):
    """Search should find the throwaway issue by its unique title."""
    from gitlab_cli.commands import cmd_search

    cfg, project, iid, title = e2e_issue

    cmd_search(cfg, {"search": title, "state": "all"}, limit=10, fmt="json")
    out = capsys.readouterr().out
    assert title in out