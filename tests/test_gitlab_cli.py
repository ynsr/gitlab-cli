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
    """Ensure hermetic tests: strip GitLab env vars unless a test sets them explicitly."""
    monkeypatch.delenv("GITLAB_URL", raising=False)
    monkeypatch.delenv("GITLAB_API_KEY", raising=False)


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

    def test_cmd_issue_update_description(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_description

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update_description(cfg, "321", "1", "New desc")
        mock_put.assert_called_once()
        captured = capsys.readouterr()
        assert "Description updated" in captured.out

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

    def test_cmd_issue_assign(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_assign

        mock_get = MagicMock(return_value=[{"id": 11, "username": "younes"}])
        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_assign(cfg, "321", "1", "younes")
        mock_put.assert_called_once()
        captured = capsys.readouterr()
        assert "assigned to younes" in captured.out

    def test_cmd_issue_assign_unassign(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_assign

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_assign(cfg, "321", "1", "")
        mock_put.assert_called_once()
        captured = capsys.readouterr()
        assert "Unassigned" in captured.out

    def test_cmd_issue_assign_user_not_found(self, monkeypatch):
        from gitlab_cli.commands import cmd_issue_assign

        mock_get = MagicMock(return_value=[])
        monkeypatch.setattr("gitlab_cli.commands.gitlab_get", mock_get)

        cfg = {"url": "https://git.x", "token": "t"}
        with pytest.raises(SystemExit):
            cmd_issue_assign(cfg, "321", "1", "ghost")

    def test_cmd_issue_update_comment(self, monkeypatch, capsys):
        from gitlab_cli.commands import cmd_issue_update_comment

        mock_put = MagicMock(return_value={})
        monkeypatch.setattr("gitlab_cli.commands.gitlab_put", mock_put)

        cfg = {"url": "https://git.x", "token": "t"}
        cmd_issue_update_comment(cfg, "321", "1", "999", "Updated body")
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
        cmd_issue_delete(cfg, "321", "1")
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
        assert "close" in main
        assert "reopen" in main
        assert "assign" in main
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

    def test_unknown_shell_exits(self):
        from gitlab_cli.completion import cmd_completion
        with pytest.raises(SystemExit):
            cmd_completion("tcsh")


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

    def test_main_issue_update_description(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "update-description", "--body", "New desc"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update_description", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_update_description_no_body(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "update-description"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "required" in captured.err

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

    def test_main_issue_assign(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "assign", "younes"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_assign", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_edit_comment(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "edit-comment", "54321", "--body", "Updated"])
        mock_cmd = MagicMock()
        monkeypatch.setattr("gitlab_cli.cli.cmd_issue_update_comment", mock_cmd)
        from gitlab_cli.cli import main
        main()
        mock_cmd.assert_called_once()

    def test_main_issue_delete(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "delete"])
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

    def test_main_issue_assign_no_user(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["gitlab-cli", "issue", "321", "3", "assign"])
        from gitlab_cli.cli import main
        with pytest.raises(SystemExit):
            main()
        captured = capsys.readouterr()
        assert "Usage" in captured.err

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