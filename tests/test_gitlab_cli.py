"""Comprehensive pytest suite for gitlab-cli with coverage target >= 80%."""

import json
import io
import os
import sys
from unittest.mock import ANY, MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    monkeypatch.delenv("GITLAB_URL", raising=False)
    monkeypatch.delenv("GITLAB_API_KEY", raising=False)
    monkeypatch.delenv("GITLAB_TIMEOUT", raising=False)
    monkeypatch.delenv("GITLAB_RETRIES", raising=False)
    monkeypatch.delenv("GITLAB_RETRY_DELAY", raising=False)


# -------------------------------------------------------------------
# Config & encryption
# -------------------------------------------------------------------


class TestConfigEncryption:
    """Encryption round-trip and edge cases."""

    def test_encrypt_decrypt_roundtrip(self):
        from gitlab_cli.config import encrypt_token, decrypt_token

        plain = "glpat-my-s3cret!@#$"
        encrypted = encrypt_token(plain)
        assert encrypted != plain
        assert isinstance(encrypted, str)
        assert decrypt_token(encrypted) == plain

    def test_decrypt_empty(self):
        from gitlab_cli.config import decrypt_token
        assert decrypt_token("") == ""

    def test_encrypt_empty(self):
        from gitlab_cli.config import encrypt_token
        assert encrypt_token("") == ""

    def test_key_file_created(self, monkeypatch, tmp_path):
        from gitlab_cli.config import encrypt_token

        config_dir = tmp_path / "gitlab-cli"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))

        assert not os.path.exists(str(config_dir / "secret.key"))
        encrypt_token("test")
        assert os.path.exists(str(config_dir / "secret.key"))
        with open(str(config_dir / "secret.key"), "rb") as f:
            key = f.read()
        assert len(key) > 0


class TestConfigLoadSave:
    """Config file read/write with encrypted token."""

    def test_save_and_load(self, monkeypatch, tmp_path):
        from gitlab_cli.config import save_config, load_config

        config_dir = tmp_path / "gitlab-cli-cfg"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))

        save_config("https://gitlab.example.com", "glpat-token")
        assert os.path.exists(str(config_dir / "config.json"))

        cfg = load_config()
        assert cfg["url"] == "https://gitlab.example.com"
        assert cfg["token"] == "glpat-token"

    def test_load_config_no_file_defaults_url(self, monkeypatch, tmp_path):
        from gitlab_cli.config import load_config

        config_dir = tmp_path / "gitlab-cli-none"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))

        cfg = load_config()
        assert cfg["url"] == "https://git.jibit.cloud"
        assert cfg["token"] is None

    def test_env_vars_override_file(self, monkeypatch, tmp_path):
        from gitlab_cli.config import save_config, load_config

        config_dir = tmp_path / "gitlab-cli-env"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setenv("GITLAB_URL", "https://env-override.example.com")
        monkeypatch.setenv("GITLAB_API_KEY", "glpat-env-token")

        save_config("https://file.example.com", "glpat-file-token")

        cfg = load_config()
        assert cfg["url"] == "https://env-override.example.com"
        assert cfg["token"] == "glpat-env-token"

    def test_env_partial_override(self, monkeypatch, tmp_path):
        from gitlab_cli.config import save_config, load_config

        config_dir = tmp_path / "gitlab-cli-part"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setenv("GITLAB_URL", "https://partial.example.com")

        save_config("https://file.example.com", "glpat-file-token")

        cfg = load_config()
        assert cfg["url"] == "https://partial.example.com"
        assert cfg["token"] == "glpat-file-token"

    def test_url_strips_trailing_slash(self, monkeypatch, tmp_path):
        from gitlab_cli.config import save_config, load_config

        config_dir = tmp_path / "gitlab-cli-slash"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))

        save_config("https://gitlab.example.com/", "glpat-tok")
        cfg = load_config()
        assert cfg["url"] == "https://gitlab.example.com"


class TestConfigMigration:
    """Migration from old ~/.gitlab-cli.json to new location."""

    def test_migration_from_old_path(self, monkeypatch, tmp_path):
        from gitlab_cli.config import load_config

        config_dir = tmp_path / "gitlab-cli-migrate"
        old_path = str(tmp_path / ".gitlab-cli.json")
        new_path = str(config_dir / "config.json")
        key_path = str(config_dir / "secret.key")

        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", new_path)
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", key_path)
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", old_path)

        with open(old_path, "w") as f:
            json.dump({"url": "https://old.example.com", "token": "glpat-old"}, f)

        cfg = load_config()
        assert cfg["url"] == "https://old.example.com"
        assert cfg["token"] == "glpat-old"
        assert not os.path.exists(old_path)
        assert os.path.exists(new_path)
        with open(new_path) as f:
            new_cfg = json.load(f)
        assert new_cfg["url"] == "https://old.example.com"
        assert new_cfg["token_encrypted"] != "glpat-old"
        assert new_cfg["token"] == ""

    def test_no_migration_if_new_exists(self, monkeypatch, tmp_path):
        from gitlab_cli.config import save_config, load_config

        config_dir = tmp_path / "gitlab-cli-nomig"
        old_path = str(tmp_path / ".gitlab-cli.json")
        new_path = str(config_dir / "config.json")
        key_path = str(config_dir / "secret.key")

        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", new_path)
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", key_path)
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", old_path)

        with open(old_path, "w") as f:
            json.dump({"url": "https://old.example.com", "token": "glpat-old"}, f)

        save_config("https://new.example.com", "glpat-new")

        cfg = load_config()
        assert cfg["url"] == "https://new.example.com"
        assert os.path.exists(old_path)

    def test_migration_corrupt_old_ignored(self, monkeypatch, tmp_path):
        from gitlab_cli.config import load_config

        config_dir = tmp_path / "gitlab-cli-corrupt"
        old_path = str(tmp_path / ".gitlab-cli.json")
        new_path = str(config_dir / "config.json")
        key_path = str(config_dir / "secret.key")

        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", new_path)
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", key_path)
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", old_path)

        with open(old_path, "w") as f:
            f.write("not-json")

        cfg = load_config()
        assert cfg["url"] == "https://git.jibit.cloud"
        assert cfg["token"] is None


# -------------------------------------------------------------------
# HTTP helpers
# -------------------------------------------------------------------


class TestHttpHelpers:
    """HTTP helper functions for GitLab API v4."""

    def test_auth_header(self):
        from gitlab_cli.http import auth_header
        cfg = {"url": "https://git.x", "token": "glpat-abc"}
        assert auth_header(cfg) == {"PRIVATE-TOKEN": "glpat-abc"}

    def test_project_ref_encodes(self):
        from gitlab_cli.http import project_ref
        assert project_ref("younes/nats-test") == "younes%2Fnats-test"
        assert project_ref("321") == "321"

    def test_gitlab_get_exists(self):
        from gitlab_cli.http import gitlab_get
        assert callable(gitlab_get)

    def test_gitlab_post_exists(self):
        from gitlab_cli.http import gitlab_post
        assert callable(gitlab_post)

    def test_gitlab_put_exists(self):
        from gitlab_cli.http import gitlab_put
        assert callable(gitlab_put)

    def test_gitlab_delete_exists(self):
        from gitlab_cli.http import gitlab_delete
        assert callable(gitlab_delete)


# -------------------------------------------------------------------
# Format helpers
# -------------------------------------------------------------------


class TestFormat:
    """Formatting helpers."""

    def test_fmt_date_empty(self):
        from gitlab_cli.format import fmt_date
        assert fmt_date("") == ""
        assert fmt_date(None) == ""

    def test_fmt_date_parses(self):
        from gitlab_cli.format import fmt_date
        result = fmt_date("2026-08-08T11:57:31.195Z")
        assert result.startswith("2026-08-08")

    def test_fmt_date_bad_format(self):
        from gitlab_cli.format import fmt_date
        result = fmt_date("not-a-date")
        assert result is not None

    def test_state_badge_known(self):
        from gitlab_cli.format import state_badge
        assert "\033[38;5;39m" in state_badge("opened")
        assert "\033[38;5;76m" in state_badge("closed")

    def test_state_badge_unknown(self):
        from gitlab_cli.format import state_badge
        assert "strange" in state_badge("strange")

    def test_labels_text_empty(self):
        from gitlab_cli.format import labels_text
        assert labels_text([]) == ""
        assert labels_text(None) == ""

    def test_labels_text_nonempty(self):
        from gitlab_cli.format import labels_text
        result = labels_text(["bug", "Doing"])
        assert "bug" in result
        assert "Doing" in result

    def test_truncate(self):
        from gitlab_cli.format import truncate
        assert truncate("short") == "short"
        long = "hello world " * 50
        t = truncate(long, 30)
        assert len(t) < len(long)
        assert t.endswith("\u2026")

    def test_truncate_empty(self):
        from gitlab_cli.format import truncate
        assert truncate("") == ""
        assert truncate(None) == ""


# -------------------------------------------------------------------
# Flags & filters
# -------------------------------------------------------------------


class TestFlags:
    """Flag parsing and param construction."""

    def test_parse_flags(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags(["--saved", "my-issues,opened", "--limit", "50", "--format", "json"])
        assert f["saved"] == ["my-issues", "opened"]
        assert f["limit"] == 50
        assert f["format"] == "json"

    def test_parse_flags_defaults(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags([])
        assert f["limit"] == 20 and f["page"] == 1 and f["format"] == "table"
        assert f["desc"] is False and f["saved"] == [] and f["body"] is None
        assert f["state"] is None
        assert f["project"] is None and f["summary"] is None
        assert f["description"] is None and f["assignee"] is None

    def test_parse_flags_body(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags(["--body", "hello world"])
        assert f["body"] == "hello world"

    def test_parse_flags_state(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags(["--state", "opened"])
        assert f["state"] == "opened"

    def test_parse_flags_page_desc(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags(["--page", "3", "--desc"])
        assert f["page"] == 3 and f["desc"] is True

    def test_parse_flags_list_filters(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags(["--list-filters"])
        assert f["list_filters"] is True

    def test_parse_flags_create(self):
        from gitlab_cli.flags import parse_flags
        r, f = parse_flags([
            "--project", "younes/nats-test", "--summary", "Fix bug",
            "--description", "Some desc", "--assignee", "jane.doe",
        ])
        assert f["project"] == "younes/nats-test"
        assert f["summary"] == "Fix bug"
        assert f["description"] == "Some desc"
        assert f["assignee"] == "jane.doe"

    def test_has_help_flag(self):
        from gitlab_cli.flags import has_help_flag
        assert has_help_flag(["--help"])
        assert has_help_flag(["-h"])
        assert not has_help_flag(["--limit", "5"])

    def test_build_params_from_saved(self):
        from gitlab_cli.flags import build_params
        params = build_params(["my-issues"], [])
        assert params["scope"] == "assigned_to_me"
        assert params["state"] == "opened"

    def test_build_params_from_raw(self):
        from gitlab_cli.flags import build_params
        params = build_params([], ["search=payment", "state=closed"])
        assert params["search"] == "payment"
        assert params["state"] == "closed"

    def test_build_params_merge(self):
        from gitlab_cli.flags import build_params
        params = build_params(["all"], ["labels=bug"])
        assert params["state"] == "all"
        assert params["labels"] == "bug"


class TestFilters:
    """Saved filter definitions."""

    def test_filters_exist(self):
        from gitlab_cli.filters import FILTERS
        for name in ["my-issues", "opened", "closed", "all", "assigned", "recent"]:
            assert name in FILTERS

    def test_resolve_filter(self):
        from gitlab_cli.filters import resolve_filter
        assert resolve_filter("my") == "my-issues"
        assert resolve_filter("opened") == "opened"
        assert resolve_filter("nope") is None

    def test_combine_filters(self):
        from gitlab_cli.filters import combine_filters
        params = combine_filters(["my-issues", "opened"])
        assert params["scope"] == "assigned_to_me"
        assert params["state"] == "opened"

    def test_combine_filters_plus_syntax(self):
        from gitlab_cli.filters import combine_filters
        params = combine_filters(["my-issues+closed"])
        assert params["scope"] == "assigned_to_me"
        assert params["state"] == "closed"

    def test_combine_filters_unknown_exits(self):
        from gitlab_cli.filters import combine_filters
        with pytest.raises(SystemExit):
            combine_filters(["nope"])


# -------------------------------------------------------------------
# Commands
# -------------------------------------------------------------------


class TestCommands:
    """Command implementations (mocked HTTP)."""

    def test_cmd_projects(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_projects

        mock_get = MagicMock(return_value=[
            {"id": 321, "path_with_namespace": "younes/nats-test", "default_branch": "main"}
        ])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_projects(cfg)
        mock_get.assert_called_once()
        captured = capsys.readouterr()
        assert "younes/nats-test" in captured.out

    def test_cmd_projects_no_results(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_projects

        mock_get = MagicMock(return_value=[])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_projects(cfg)
        captured = capsys.readouterr()
        assert "No projects" in captured.out

    def test_cmd_projects_json(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_projects

        mock_get = MagicMock(return_value=[{"id": 1, "path_with_namespace": "a/b"}])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_projects(cfg, fmt="json")
        captured = capsys.readouterr()
        assert '"path_with_namespace"' in captured.out

    def test_cmd_search(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_search

        mock_get = MagicMock(return_value=[{
            "iid": 3, "project_id": 321, "title": "Test issue",
            "state": "opened", "labels": ["bug"],
            "author": {"username": "younes"},
            "created_at": "2026-08-08T11:57:31.195Z",
            "references": {"full": "younes/nats-test#3"},
        }])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_search(cfg, {"state": "opened"})
        mock_get.assert_called_once()
        captured = capsys.readouterr()
        assert "Test issue" in captured.out

    def test_cmd_search_no_results(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_search

        mock_get = MagicMock(return_value=[])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_search(cfg, {"state": "opened"})
        captured = capsys.readouterr()
        assert "No issues" in captured.out

    def test_cmd_search_json(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_search

        mock_get = MagicMock(return_value=[{"iid": 1, "title": "x"}])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_search(cfg, {"state": "opened"}, fmt="json")
        captured = capsys.readouterr()
        assert '"iid": 1' in captured.out

    def test_cmd_issue(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue

        mock_get = MagicMock(side_effect=[
            {
                "iid": 3, "title": "Test issue", "state": "opened",
                "author": {"username": "younes"}, "assignees": [],
                "labels": ["bug"], "created_at": "2026-08-08T11:57:31.195Z",
                "updated_at": "2026-08-08T11:58:31.195Z",
                "web_url": "https://git.x/younes/nats-test/-/issues/3",
                "description": "A description",
            },
            [{"id": 99913, "author": {"username": "younes"},
              "created_at": "2026-08-08T11:57:31.195Z", "body": "A comment", "system": False}],
        ])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue(cfg, "younes/nats-test", "3")
        captured = capsys.readouterr()
        assert "Test issue" in captured.out
        assert "A comment" in captured.out

    def test_cmd_issue_comments(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_comments

        mock_get = MagicMock(return_value=[
            {"id": 1, "author": {"username": "a"}, "created_at": "2026-08-08T11:57:31.195Z", "body": "one", "system": False},
            {"id": 2, "author": {"username": "b"}, "created_at": "2026-08-08T11:58:31.195Z", "body": "two", "system": False},
        ])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_comments(cfg, "321", "1")
        captured = capsys.readouterr()
        assert "one" in captured.out

    def test_cmd_issue_comments_filters_system(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_comments

        mock_get = MagicMock(return_value=[
            {"id": 1, "author": {"username": "a"}, "body": "real", "system": False},
            {"id": 2, "author": {"username": "b"}, "body": "system note", "system": True},
        ])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_comments(cfg, "321", "1")
        captured = capsys.readouterr()
        assert "real" in captured.out
        assert "system note" not in captured.out

    def test_cmd_issue_comments_no_results(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_comments

        mock_get = MagicMock(return_value=[{"id": 1, "system": True}])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_comments(cfg, "321", "1")
        captured = capsys.readouterr()
        assert "No comments" in captured.out

    def test_cmd_issue_comment(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_comment

        mock_get = MagicMock(return_value={
            "id": 99913, "author": {"username": "younes"},
            "created_at": "2026-08-08T11:57:31.195Z",
            "updated_at": "2026-08-08T11:58:31.195Z", "body": "Full body",
        })
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_comment(cfg, "321", "1", "99913")
        captured = capsys.readouterr()
        assert "Full body" in captured.out

    def test_cmd_issue_comment_json(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_comment

        mock_get = MagicMock(return_value={"id": 99913, "body": "x"})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_comment(cfg, "321", "1", "99913", fmt="json")
        captured = capsys.readouterr()
        assert '"id": 99913' in captured.out

    def test_cmd_issue_add_comment(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_add_comment

        mock_post = MagicMock(return_value={"id": 999, "created_at": "2026-08-08T11:57:31.195Z"})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_post", mock_post)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_add_comment(cfg, "321", "1", "New comment")
        mock_post.assert_called_once()
        captured = capsys.readouterr()
        assert "999" in captured.out

    def test_cmd_issue_add_comment_empty_exits(self, monkeypatch):
        from gitlab_cli.commands import cmd_issue_add_comment

        cfg = {"url": "https://git.x", "token": "t"}
        monkeypatch.setattr("sys.stdin", io.StringIO(""))
        with pytest.raises(SystemExit):
            cmd_issue_add_comment(cfg, "321", "1", "")

    def test_cmd_create_issue(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_create_issue

        mock_post = MagicMock(return_value={"iid": 42, "web_url": "https://git.x/ns/proj/-/issues/42"})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_post", mock_post)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_create_issue(cfg, "younes/nats-test", "My new issue")
        payload = mock_post.call_args[0][2]
        assert payload["title"] == "My new issue"
        captured = capsys.readouterr()
        assert "#42" in captured.out

    def test_cmd_create_issue_full_options(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_create_issue

        mock_post = MagicMock(return_value={"iid": 43, "web_url": "https://git.x/ns/proj/-/issues/43"})
        mock_get = MagicMock(return_value=[{"id": 11, "username": "jane.doe"}])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_post", mock_post)
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_create_issue(
            cfg, "younes/nats-test", "Bug summary",
            description="Some description", assignee="jane.doe",
        )
        payload = mock_post.call_args[0][2]
        assert payload["title"] == "Bug summary"
        assert payload["description"] == "Some description"
        assert payload["assignee_ids"] == [11]

    def test_cmd_create_issue_json(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_create_issue

        mock_post = MagicMock(return_value={"iid": 44, "web_url": "https://git.x/ns/proj/-/issues/44"})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_post", mock_post)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_create_issue(cfg, "younes/nats-test", "Summary", fmt="json")
        captured = capsys.readouterr()
        assert '"iid": 44' in captured.out

    def test_cmd_issue_update_state_close(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_state

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update_state(cfg, "321", "1", "close")
        mock_put.assert_called_once()
        captured = capsys.readouterr()
        assert "closed" in captured.out

    def test_cmd_issue_update_state_bad_exits(self, monkeypatch):
        from gitlab_cli.commands import cmd_issue_update_state

        cfg = {"url": "https://git.x", "token": "t"}
        with pytest.raises(SystemExit):
            cmd_issue_update_state(cfg, "321", "1", "bogus")

    def test_cmd_issue_update(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update(cfg, "321", "1", summary="New title", description="New desc")
        payload = mock_put.call_args[0][2]
        assert payload["title"] == "New title"
        assert payload["description"] == "New desc"
        captured = capsys.readouterr()
        assert "Updated" in captured.out

    def test_cmd_issue_update_single_field(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update(cfg, "321", "1", summary="Only title")
        payload = mock_put.call_args[0][2]
        assert payload == {"title": "Only title"}

    def test_cmd_issue_update_no_fields_exits(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update

        cfg = {"url": "https://git.x", "token": "t"}
        with pytest.raises(SystemExit):
            cmd_issue_update(cfg, "321", "1")
        captured = capsys.readouterr()
        assert "nothing to update" in captured.err

    def test_cmd_issue_update_assign(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update

        mock_get = MagicMock(return_value=[{"id": 11, "username": "younes"}])
        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update(cfg, "321", "1", assignee="younes")
        payload = mock_put.call_args[0][2]
        assert payload["assignee_ids"] == [11]

    def test_cmd_issue_update_unassign(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update(cfg, "321", "1", assignee="")
        payload = mock_put.call_args[0][2]
        assert payload == {"assignee_ids": []}

    def test_cmd_issue_update_assign_user_not_found(self, monkeypatch):
        from gitlab_cli.commands import cmd_issue_update

        mock_get = MagicMock(return_value=[])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        with pytest.raises(SystemExit):
            cmd_issue_update(cfg, "321", "1", assignee="ghost")

    def test_cmd_issue_update_comment(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_comment

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update_comment(cfg, "321", "1", "999", "Updated body", yes=True)
        mock_put.assert_called_once()
        captured = capsys.readouterr()
        assert "updated" in captured.out

    def test_cmd_issue_update_comment_empty_exits(self, monkeypatch):
        from gitlab_cli.commands import cmd_issue_update_comment

        cfg = {"url": "https://git.x", "token": "t"}
        with pytest.raises(SystemExit):
            cmd_issue_update_comment(cfg, "321", "1", "999", "")

    def test_cmd_issue_delete(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_delete

        mock_delete = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_delete", mock_delete)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_delete(cfg, "321", "1", yes=True)
        mock_delete.assert_called_once()
        captured = capsys.readouterr()
        assert "deleted" in captured.out

    def test_cmd_setup_interactive(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_setup

        monkeypatch.setattr("builtins.input",
                            lambda prompt="": "https://git.x.com" if "URL" in prompt else "glpat-secret")
        mock_save = MagicMock()
        monkeypatch.setattr("gitlab_cli.commands.save_config", mock_save)

        cmd_setup({"url": "", "token": ""})
        mock_save.assert_called_once()

    def test_cmd_setup_with_defaults(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_setup

        monkeypatch.setattr("builtins.input", lambda prompt="": "")
        mock_save = MagicMock()
        monkeypatch.setattr("gitlab_cli.commands.save_config", mock_save)

        cmd_setup({"url": "https://default.x.com", "token": "glpat-default"})
        mock_save.assert_called_once()

    def test_cmd_setup_no_token_exits(self, monkeypatch):
        from gitlab_cli.commands import cmd_setup

        monkeypatch.setattr("builtins.input", lambda prompt="": "")
        with pytest.raises(SystemExit):
            cmd_setup({"url": "https://default.x.com", "token": ""})


# -------------------------------------------------------------------
# Help texts
# -------------------------------------------------------------------


class TestHelpTexts:
    def test_help_texts_exist(self):
        from gitlab_cli.help_texts import HELP
        for t in ["main", "search", "issue", "projects", "setup"]:
            assert len(HELP.get(t, "")) > 50

    def test_help_contains_new_commands(self):
        from gitlab_cli.help_texts import HELP
        main = HELP["main"]
        assert "create" in main
        assert "update" in main
        assert "close" in main
        assert "reopen" in main
        assert "delete" in main

    def test_print_help(self, capsys):
        from gitlab_cli.help_texts import print_help
        print_help("main")
        captured = capsys.readouterr()
        assert "GITLAB-CLI HELP" in captured.out


# -------------------------------------------------------------------
# Completion
# -------------------------------------------------------------------


class TestCompletion:
    """Completion script generators."""

    def test_bash_completion(self, capsys):
        from gitlab_cli.completion import cmd_completion
        cmd_completion("bash")
        captured = capsys.readouterr()
        assert "gitlab-cli" in captured.out
        assert "_init_completion" in captured.out

    def test_zsh_completion(self, capsys):
        from gitlab_cli.completion import cmd_completion
        cmd_completion("zsh")
        captured = capsys.readouterr()
        assert "_arguments" in captured.out

    def test_fish_completion(self, capsys):
        from gitlab_cli.completion import cmd_completion
        cmd_completion("fish")
        captured = capsys.readouterr()
        assert "complete -c" in captured.out
        # scoping bug regression: issue sub-flags must key off token 5, not top-level
        assert "__fish_gitlab_cli_using_issue_sub" in captured.out
        assert "using_command comments" not in captured.out

    def test_unknown_shell_exits(self):
        from gitlab_cli.completion import cmd_completion
        with pytest.raises(SystemExit):
            cmd_completion("tcsh")

    def test_eval_lines(self):
        from gitlab_cli.completion import eval_line
        assert eval_line("bash") == 'eval "$(gitlab-cli completion bash)"'
        assert eval_line("zsh") == 'eval "$(gitlab-cli completion zsh)"'
        assert eval_line("fish") == "gitlab-cli completion fish | source"

    def test_install_snippet_markers(self):
        from gitlab_cli.completion import install_snippet, START_MARKER, END_MARKER
        for shell in ("bash", "zsh", "fish"):
            snippet = install_snippet(shell)
            assert snippet.startswith(START_MARKER)
            assert snippet.rstrip("\n").endswith(END_MARKER)
            assert "gitlab-cli completion" in snippet
        assert "compinit" in install_snippet("zsh")
        assert "compinit" not in install_snippet("bash")

    def test_install_completion_idempotent(self, tmp_path):
        from gitlab_cli.completion import install_completion
        rc = tmp_path / "bashrc"
        rc.write_text("export FOO=1\n")
        rc_path, changed = install_completion("bash", rc)
        assert changed
        text = rc.read_text()
        assert "export FOO=1" in text
        assert 'eval "$(gitlab-cli completion bash)"' in text
        # stale block replaced, not duplicated
        assert text.count(">>> gitlab-cli completions >>>") == 1
        # .bak keeps the original
        bak = tmp_path / "bashrc.bak"
        assert bak.read_text() == "export FOO=1\n"
        # second run: byte-identical no-op
        before = rc.read_bytes()
        rc_path2, changed2 = install_completion("bash", rc)
        assert not changed2
        assert rc_path2 == rc_path
        assert rc.read_bytes() == before

    def test_install_completion_replaces_stale_block(self, tmp_path):
        from gitlab_cli.completion import install_completion, START_MARKER, END_MARKER
        rc = tmp_path / "zshrc"
        rc.write_text(f"# old\ncd ~/old-dir\n{START_MARKER}\neval \"$(stale-tool)\"\n{END_MARKER}\nkeep-me\n")
        _, changed = install_completion("zsh", rc)
        assert changed
        text = rc.read_text()
        assert "keep-me" in text
        assert "stale-tool" not in text
        assert text.count(START_MARKER) == 1
        assert "compinit" in text

    def test_install_completion_unsupported_shell(self, tmp_path):
        from gitlab_cli.completion import install_completion
        with pytest.raises(ValueError):
            install_completion("tcsh", tmp_path / "rc")

    def test_detect_shell(self, monkeypatch):
        from gitlab_cli.completion import detect_shell
        monkeypatch.setenv("SHELL", "/bin/bash")
        assert detect_shell() == "bash"
        monkeypatch.setenv("SHELL", "/usr/bin/fish")
        assert detect_shell() == "fish"
        monkeypatch.setenv("SHELL", "/bin/tcsh")
        assert detect_shell() is None
        monkeypatch.setenv("SHELL", "")
        assert detect_shell() is None



# -------------------------------------------------------------------
# CLI dispatch
# -------------------------------------------------------------------


class TestCLIDispatch:
    """CLI _dispatch() with mocked commands."""

    @pytest.fixture(autouse=True)
    def _setup(self, monkeypatch, tmp_path):
        config_dir = tmp_path / "gitlab-cli-test"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        from gitlab_cli.config import save_config
        save_config("https://git.x.com", "glpat-test")

    def _dispatch(self, monkeypatch, argv, module="gitlab_cli.cli"):
        monkeypatch.setattr("sys.argv", argv)
        from gitlab_cli.cli import _dispatch
        cfg = {"url": "https://git.x.com", "token": "glpat-test"}
        return _dispatch(cfg)

    def test_main_shows_usage_no_args(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "Usage" in captured.out

    def test_main_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "--help"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "GITLAB-CLI HELP" in captured.out

    def test_main_setup(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "setup"])
        mock_setup = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_setup", mock_setup)
        from gitlab_cli.cli import main
        main()
        mock_setup.assert_called_once()

    def test_main_completion_bash(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "bash"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "gitlab-cli" in captured.out

    def test_main_projects(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "projects"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_projects", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_search(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "search", "state=opened"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_search", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_comments(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "comments"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_comments", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_create(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "create", "--project", "321", "--summary", "New issue"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_create_issue", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_create_missing_args(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "create", "--summary", "No project"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_main_issue_update(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "update", "--summary", "New title"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_update_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "update", "-h"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "update" in captured.out

    def test_main_issue_close(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "close"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update_state", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_reopen(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "reopen"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update_state", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_edit_comment(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "edit-comment", "54321", "--body", "Updated", "--yes"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update_comment", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_delete(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "delete", "--yes"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_delete", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_unknown_command(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "blargh"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Unknown" in captured.err

    def test_main_unknown_issue_subcommand(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "blargh"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Unknown" in captured.err

    def test_main_no_config_stops(self, monkeypatch, capsys, tmp_path):
        config_dir = tmp_path / "gitlab-cli-nocfg"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "projects"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "not configured" in captured.err

    def test_main_setup_no_config_ok(self, monkeypatch, capsys, tmp_path):
        config_dir = tmp_path / "gitlab-cli-setup"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "setup"])
        mock_setup = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_setup", mock_setup)
        from gitlab_cli.cli import main
        main()
        mock_setup.assert_called_once()

    def test_main_completion_no_config_ok(self, monkeypatch, capsys, tmp_path):
        config_dir = tmp_path / "gitlab-cli-compl"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "bash"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "gitlab-cli" in captured.out

    def test_main_version(self, monkeypatch, capsys, tmp_path):
        config_dir = tmp_path / "gitlab-cli-ver"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "--version"])
        from gitlab_cli.cli import main
        from gitlab_cli import __version__
        main()
        captured = capsys.readouterr()
        assert "gitlab-cli" in captured.out
        assert __version__ in captured.out

    def test_completion_install_dispatch(self, monkeypatch, capsys, tmp_path):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "install", "bash", "--rcfile", str(tmp_path / "rc"), "--yes"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "installed" in captured.err
        assert 'eval "$(gitlab-cli completion bash)"' in (tmp_path / "rc").read_text()

    def test_completion_install_already_installed(self, monkeypatch, capsys, tmp_path):
        from gitlab_cli.completion import install_completion
        rc = tmp_path / "rc"
        install_completion("fish", rc)
        monkeypatch.setattr("sys.stdin", io.StringIO())  # non-tty: no prompt
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "install", "fish", "--rcfile", str(rc)])
        from gitlab_cli.cli import main
        main()
        assert "already installed" in capsys.readouterr().err

    def test_completion_install_no_shell_detected(self, monkeypatch, capsys):
        monkeypatch.setenv("SHELL", "")
        monkeypatch.setattr("sys.stdin", io.StringIO())
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "install"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        assert "cannot detect shell" in capsys.readouterr().err

    def test_completion_install_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "install", "--help"])
        from gitlab_cli.cli import main
        main()
        assert "Usage" in capsys.readouterr().out

    def test_issue_delete_requires_yes(self, monkeypatch, capsys):
        """Real cmd_issue_delete: without --yes nothing is deleted and it exits."""
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "delete"])
        from gitlab_cli.cli import main
        with patch("gitlab_cli.commands.gitlab_delete") as mock_api:
            with pytest.raises(SystemExit):
                main()
        captured = capsys.readouterr()
        assert "--yes" in captured.err
        mock_api.assert_not_called()

    def test_issue_delete_dry_run(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_delete
        with patch("gitlab_cli.commands.gitlab_delete") as mock_api:
            cmd_issue_delete({"url": "https://git.x.com", "token": "t"}, "321", "3", dry_run=True)
        captured = capsys.readouterr()
        assert "DRY-RUN" in captured.out
        mock_api.assert_not_called()

    def test_issue_delete_yes_calls_api(self):
        from gitlab_cli.commands import cmd_issue_delete
        with patch("gitlab_cli.commands.gitlab_delete") as mock_api:
            cmd_issue_delete({"url": "https://git.x.com", "token": "t"}, "321", "3", yes=True)
        mock_api.assert_called_once()

    def test_issue_edit_comment_requires_yes(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_comment
        with patch("gitlab_cli.commands.gitlab_put") as mock_api:
            with pytest.raises(SystemExit):
                cmd_issue_update_comment({"url": "https://git.x.com", "token": "t"}, "321", "3", "5", "New body")
        captured = capsys.readouterr()
        assert "--yes" in captured.err
        mock_api.assert_not_called()

    def test_issue_edit_comment_dry_run(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_comment
        with patch("gitlab_cli.commands.gitlab_put") as mock_api:
            cmd_issue_update_comment({"url": "https://git.x.com", "token": "t"}, "321", "3", "5", "New body", dry_run=True)
        captured = capsys.readouterr()
        assert "DRY-RUN" in captured.out
        mock_api.assert_not_called()

    def test_network_flags_reach_cfg(self, monkeypatch):
        """--timeout/--retries/--retry-delay on argv must land in the cfg handed to commands."""
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "projects", "--timeout", "7", "--retries", "5", "--retry-delay", "0.25"])
        captured_cfg = {}
        def fake_projects(cfg, **kw):
            captured_cfg.update(cfg)
        monkeypatch.setattr("gitlab_cli.cli.cmd_projects", fake_projects)
        from gitlab_cli.cli import main
        main()
        assert captured_cfg["timeout"] == 7.0
        assert captured_cfg["retries"] == 5
        assert captured_cfg["retry_delay"] == 0.25


# -------------------------------------------------------------------
# CLI edge cases coverage
# -------------------------------------------------------------------


class TestCLIDispatchEdgeCases:
    @pytest.fixture(autouse=True)
    def _setup(self, monkeypatch, tmp_path):
        config_dir = tmp_path / "gitlab-cli-edge"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        from gitlab_cli.config import save_config
        save_config("https://git.x.com", "glpat-test")

    def test_main_search_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "search", "--help"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "search" in captured.out.lower()

    def test_main_search_list_filters(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "search", "--list-filters"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "my-issues" in captured.out

    def test_main_search_no_params(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "search"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "search" in captured.out.lower() or "search" in captured.err.lower()

    def test_main_projects_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "projects", "--help"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "projects" in captured.out.lower()

    def test_main_projects_search_arg(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "projects", "payments"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_projects", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()
        args, kwargs = mock_cmd.call_args
        assert kwargs["search"] == "payments"

    def test_main_completion_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion", "--help"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "GITLAB-CLI HELP" in captured.out

    def test_main_completion_no_shell(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "completion"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_main_issue_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "--help"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "issue" in captured.out.lower()

    def test_main_issue_no_args(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_main_issue_comment_no_id(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "comment"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_main_issue_add_comment_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "add-comment", "-h"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "issue" in captured.out.lower()

    def test_main_issue_update_no_flags_exits(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "update"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "nothing to update" in captured.err

    def test_main_issue_edit_comment_no_id(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "edit-comment"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_setup_help(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "setup", "-h"])
        from gitlab_cli.cli import main
        main()
        captured = capsys.readouterr()
        assert "setup" in captured.out.lower()


# -------------------------------------------------------------------
# HTTP request coverage
# -------------------------------------------------------------------


class TestHTTPRequest:
    """Request path coverage for http._request."""

    def test_jira_get_calls_request(self):
        from gitlab_cli.http import gitlab_get
        cfg = {"url": "https://git.x", "token": "t"}
        with patch("gitlab_cli.http._request") as mock_req:
            gitlab_get(cfg, "projects")
            mock_req.assert_called_once_with(cfg, "GET", "projects", params=None)

    def test_gitlab_post_calls_request(self):
        from gitlab_cli.http import gitlab_post
        cfg = {"url": "https://git.x", "token": "t"}
        with patch("gitlab_cli.http._request") as mock_req:
            gitlab_post(cfg, "issues", {"body": "x"})
            mock_req.assert_called_once_with(cfg, "POST", "issues", data={"body": "x"}, params=None)

    def test_gitlab_put_calls_request(self):
        from gitlab_cli.http import gitlab_put
        cfg = {"url": "https://git.x", "token": "t"}
        with patch("gitlab_cli.http._request") as mock_req:
            gitlab_put(cfg, "issues/1", {"state_event": "close"})
            mock_req.assert_called_once_with(cfg, "PUT", "issues/1", data={"state_event": "close"}, params=None)

    def test_gitlab_delete_calls_request(self):
        from gitlab_cli.http import gitlab_delete
        cfg = {"url": "https://git.x", "token": "t"}
        with patch("gitlab_cli.http._request") as mock_req:
            gitlab_delete(cfg, "issues/1")
            mock_req.assert_called_once_with(cfg, "DELETE", "issues/1", params=None)

    def test_request_success(self):
        import gitlab_cli.http as http_mod

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def readable(self):
                return True

            def read(self):
                return b'{"ok": true}'

        cfg = {"url": "https://git.x", "token": "t"}
        with patch("urllib.request.urlopen", return_value=FakeResp()):
            result = http_mod._request(cfg, "GET", "projects")
        assert result == {"ok": True}

    def test_request_204_no_body(self):
        import gitlab_cli.http as http_mod

        class FakeResp:
            status = 204

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def readable(self):
                return True

            def read(self):
                return b""

        cfg = {"url": "https://git.x", "token": "t"}
        with patch("urllib.request.urlopen", return_value=FakeResp()):
            result = http_mod._request(cfg, "DELETE", "issues/1")
        assert result == {}

    def test_request_http_error(self):
        import urllib.error
        import gitlab_cli.http as http_mod

        class FakeErr(urllib.error.HTTPError):
            def __init__(self):
                super().__init__("url", 404, "Not Found", {}, None)
                self.body = b'{"message": "Not Found"}'

            def read(self):
                return self.body

        cfg = {"url": "https://git.x", "token": "t"}
        with patch("urllib.request.urlopen", side_effect=FakeErr()):
            with pytest.raises(SystemExit):
                http_mod._request(cfg, "GET", "projects")

    def test_request_http_error_non_json(self):
        import urllib.error
        import gitlab_cli.http as http_mod

        class FakeErr(urllib.error.HTTPError):
            def __init__(self):
                super().__init__("url", 500, "Server Error", {}, None)
                self.body = b"plain text error"

            def read(self):
                return self.body

        cfg = {"url": "https://git.x", "token": "t"}
        with patch("urllib.request.urlopen", side_effect=FakeErr()):
            with pytest.raises(SystemExit):
                http_mod._request(cfg, "GET", "projects")

    def test_request_url_error(self):
        import urllib.error
        import gitlab_cli.http as http_mod

        class FakeURLError(urllib.error.URLError):
            def __init__(self):
                super().__init__("connection refused")

        cfg = {"url": "https://git.x", "token": "t"}
        with patch("urllib.request.urlopen", side_effect=FakeURLError()):
            with pytest.raises(SystemExit):
                http_mod._request(cfg, "GET", "projects")

    def test_request_url_error_retries_then_succeeds(self):
        """Connection errors are retried with exponential backoff, then succeed."""
        import urllib.error
        import gitlab_cli.http as http_mod

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def readable(self):
                return True

            def read(self):
                return b'{"ok": true}'

        ok = FakeResp()
        cfg = {"url": "https://git.x", "token": "t", "retries": 2, "retry_delay": 0.5}
        with patch("gitlab_cli.http.time.sleep") as mock_sleep:
            with patch("urllib.request.urlopen", side_effect=[urllib.error.URLError("refused"), ok]):
                result = http_mod._request(cfg, "GET", "projects")
        assert result == {"ok": True}
        mock_sleep.assert_called_once_with(0.5)  # delay * 2**0

    def test_request_exponential_backoff_delays(self):
        import urllib.error
        import gitlab_cli.http as http_mod

        cfg = {"url": "https://git.x", "token": "t", "retries": 3, "retry_delay": 1.0}
        err = urllib.error.URLError("down")
        with patch("gitlab_cli.http.time.sleep") as mock_sleep:
            with patch("urllib.request.urlopen", side_effect=err):
                with pytest.raises(SystemExit):
                    http_mod._request(cfg, "GET", "projects")
        assert [c.args[0] for c in mock_sleep.call_args_list] == [1.0, 2.0, 4.0]

    def test_request_retries_5xx_not_4xx(self):
        import urllib.error
        import gitlab_cli.http as http_mod

        def http_error(code):
            return urllib.error.HTTPError("url", code, "err", {}, io.BytesIO(b'{"message": "boom"}'))

        ok = MagicMock(status=200, readable=lambda: True, read=lambda: b'{"ok": true}', __enter__=lambda s: s, __exit__=lambda s, *a: False)
        cfg = {"url": "https://git.x", "token": "t", "retries": 2, "retry_delay": 0.1}
        # 500 retried: two failures then success — 3 calls, sleeps happened
        with patch("gitlab_cli.http.time.sleep"):
            with patch("urllib.request.urlopen", side_effect=[http_error(500), http_error(500), ok]):
                assert http_mod._request(cfg, "GET", "x") == {"ok": True}
        # 404 not retried: first failure exits immediately
        with patch("gitlab_cli.http.time.sleep") as mock_sleep:
            with patch("urllib.request.urlopen", side_effect=http_error(404)):
                with pytest.raises(SystemExit):
                    http_mod._request(cfg, "GET", "x")
        mock_sleep.assert_not_called()

    def test_request_timeout_and_retries_from_cfg(self):
        """cfg timeout/retries/retry_delay flow into urlopen and the retry loop."""
        import gitlab_cli.http as http_mod

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def readable(self):
                return True

            def read(self):
                return b"{}"

        cfg = {"url": "https://git.x", "token": "t", "timeout": 7, "retries": 0}
        with patch("gitlab_cli.http.time.sleep") as mock_sleep:
            with patch("urllib.request.urlopen", return_value=FakeResp()) as mock_open:
                http_mod._request(cfg, "GET", "projects")
        assert mock_open.call_args.kwargs["timeout"] == 7
        mock_sleep.assert_not_called()  # retries=0 → single attempt, no sleeps

    def test_request_timeout_error_is_retried(self):
        """A socket timeout (TimeoutError) counts as transient and is retried."""
        import gitlab_cli.http as http_mod

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def readable(self):
                return True

            def read(self):
                return b"{}"

        cfg = {"url": "https://git.x", "token": "t", "retries": 1, "retry_delay": 0.1}
        with patch("gitlab_cli.http.time.sleep") as mock_sleep:
            with patch("urllib.request.urlopen", side_effect=[TimeoutError("timed out"), FakeResp()]):
                assert http_mod._request(cfg, "GET", "projects") == {}
        mock_sleep.assert_called_once_with(0.1)


class TestNetworkOverrides:
    """CLI flag merging for --timeout/--retries/--retry-delay."""

    def test_network_overrides_empty(self):
        from gitlab_cli.flags import network_overrides
        assert network_overrides(["projects"]) == {"timeout": None, "retries": None, "retry_delay": None}

    def test_network_overrides_values(self):
        from gitlab_cli.flags import network_overrides
        got = network_overrides(["--timeout", "12", "search", "--retries", "4", "--retry-delay", "0.5"])
        assert got == {"timeout": 12.0, "retries": 4, "retry_delay": 0.5}

    def test_network_overrides_invalid_value_exits(self, capsys):
        from gitlab_cli.flags import network_overrides
        with pytest.raises(SystemExit):
            network_overrides(["--timeout", "abc"])
        assert "invalid value" in capsys.readouterr().err

    def test_apply_network_overrides_merges_only_set(self):
        from gitlab_cli.flags import apply_network_overrides
        cfg = {"url": "https://x", "retries": 2}
        merged = apply_network_overrides(cfg, {"timeout": 5, "retries": None, "retry_delay": None})
        assert merged == {"url": "https://x", "retries": 2, "timeout": 5}
        assert cfg == {"url": "https://x", "retries": 2}  # original untouched

    def test_parse_flags_network_keys(self):
        from gitlab_cli.flags import parse_flags
        _, flags = parse_flags(["--timeout", "9", "--retries", "1", "--retry-delay", "2"])
        assert flags["timeout"] == 9.0
        assert flags["retries"] == 1
        assert flags["retry_delay"] == 2.0
        assert flags["yes"] is False
        assert flags["dry_run"] is False

    def test_parse_flags_yes_force_dry_run(self):
        from gitlab_cli.flags import parse_flags
        _, flags = parse_flags(["--force", "--dry-run"])
        assert flags["yes"] is True
        assert flags["dry_run"] is True


class TestConfigNetworkEnv:
    """GITLAB_TIMEOUT/GITLAB_RETRIES/GITLAB_RETRY_DELAY env overrides."""

    def test_env_network_vars(self, monkeypatch, tmp_path):
        from gitlab_cli.config import load_config

        config_dir = tmp_path / "gitlab-cli-net"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setenv("GITLAB_TIMEOUT", "15")
        monkeypatch.setenv("GITLAB_RETRIES", "0")
        monkeypatch.setenv("GITLAB_RETRY_DELAY", "2.5")
        cfg = load_config()
        assert cfg["timeout"] == 15.0
        assert cfg["retries"] == 0
        assert cfg["retry_delay"] == 2.5

    def test_env_network_vars_invalid_ignored(self, monkeypatch, tmp_path, capsys):
        from gitlab_cli.config import load_config

        config_dir = tmp_path / "gitlab-cli-netbad"
        monkeypatch.setattr("gitlab_cli.config.CONFIG_DIR", str(config_dir))
        monkeypatch.setattr("gitlab_cli.config.CONFIG_PATH", str(config_dir / "config.json"))
        monkeypatch.setattr("gitlab_cli.config.KEY_PATH", str(config_dir / "secret.key"))
        monkeypatch.setattr("gitlab_cli.config._OLD_CONFIG_PATH", str(tmp_path / ".gitlab-cli.json"))
        monkeypatch.setenv("GITLAB_TIMEOUT", "soon")
        cfg = load_config()
        assert cfg["timeout"] is None  # falls back to http defaults
        assert "GITLAB_TIMEOUT" in capsys.readouterr().err