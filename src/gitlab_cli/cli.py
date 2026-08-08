"""CLI dispatcher — main entry point for gitlab-cli."""

import sys

from gitlab_cli.config import load_config
from gitlab_cli.help_texts import print_help
from gitlab_cli.flags import parse_flags, has_help_flag, build_params
from gitlab_cli.commands import (
    cmd_projects,
    cmd_search,
    cmd_issue,
    cmd_issue_comments,
    cmd_issue_comment,
    cmd_issue_add_comment,
    cmd_setup,
    cmd_issue_update_description,
    cmd_issue_update_state,
    cmd_issue_assign,
    cmd_issue_update_comment,
    cmd_issue_delete,
)
from gitlab_cli.completion import cmd_completion


def print_usage_err():
    """Print short usage to stderr."""
    print("Usage: gitlab-cli <command> [args...] [-h]", file=sys.stderr)
    print("Commands: projects, search, issue, setup, help, completion", file=sys.stderr)


def _dispatch(cfg):
    """Run the requested command. Returns the command's value (may be None)."""
    cmd = sys.argv[1]
    args = sys.argv[2:]

    # --help / -h / help on root command
    if cmd in ("--help", "-h", "help"):
        print_help("main")
        return

    if cmd == "setup":
        if has_help_flag(args):
            print_help("setup")
            return
        return cmd_setup(cfg)

    if cmd == "completion":
        if has_help_flag(args) or not args:
            if not args:
                print("Usage: gitlab-cli completion <shell>", file=sys.stderr)
                print("Shells: bash, zsh, fish", file=sys.stderr)
                print("  gitlab-cli completion bash   # print bash completion script", file=sys.stderr)
                print("  gitlab-cli completion zsh    # print zsh completion script", file=sys.stderr)
                print("  gitlab-cli completion fish   # print fish completion script", file=sys.stderr)
                return
            print_help("main")
            return
        return cmd_completion(args[0])

    # --- projects ---
    if cmd == "projects":
        if has_help_flag(args):
            print_help("projects")
            return
        rest, flags = parse_flags(args)
        search = " ".join(rest) if rest else None
        return cmd_projects(cfg, limit=flags["limit"], search=search, fmt=flags["format"])

    # --- search ---
    if cmd == "search":
        if has_help_flag(args):
            print_help("search")
            return
        rest, flags = parse_flags(args)
        if flags.get("list_filters"):
            from gitlab_cli.filters import FILTERS
            print("AVAILABLE SAVED FILTERS:\n")
            for name in sorted(FILTERS.keys()):
                info = FILTERS[name]
                print(f"  {name:20} {info['desc']}")
                print(f"  {'':20} params: {info['params']}")
                print()
            print("EXAMPLES:")
            print("  gitlab-cli search --saved my-issues                        # single filter")
            print("  gitlab-cli search --saved my-issues+opened                 # merge filters")
            print("  gitlab-cli search 'search=payment' 'state=opened'          # raw params")
            print("  gitlab-cli search --saved all --limit 5 --format json      # with flags")
            return
        params = build_params(flags["saved"], rest)
        if not params:
            print_help("search")
            sys.exit(1)
        return cmd_search(cfg, params, flags["limit"], flags["page"], flags["format"])

    # --- issue ---
    if cmd == "issue":
        if has_help_flag(args):
            print_help("issue")
            return
        if len(args) < 2:
            print("Usage: gitlab-cli issue <project> <iid> [comments|comment|add-comment|...]", file=sys.stderr)
            sys.exit(1)
        project = args[0]
        iid = args[1]
        sub = args[2] if len(args) > 2 else None

        # issue <project> <iid>
        if sub is None:
            return cmd_issue(cfg, project, iid)

        sub_args = args[3:]

        # issue <project> <iid> -h / --help
        if sub in ("--help", "-h"):
            print_help("issue")
            return

        # issue <project> <iid> comments
        if sub == "comments":
            if has_help_flag(sub_args):
                print_help("issue")
                return
            rest, flags = parse_flags(sub_args)
            return cmd_issue_comments(
                cfg, project, iid,
                limit=flags["limit"],
                page=flags["page"],
                desc=flags["desc"],
                fmt=flags["format"],
            )

        # issue <project> <iid> comment <id>
        if sub == "comment":
            if not sub_args or has_help_flag(sub_args):
                print("Usage: gitlab-cli issue <project> <iid> comment <comment-id> [--format json]", file=sys.stderr)
                sys.exit(1) if not sub_args else print_help("issue")
                return
            cmt_id = sub_args[0]
            rest, flags = parse_flags(sub_args[1:])
            return cmd_issue_comment(cfg, project, iid, cmt_id, flags["format"])

        # issue <project> <iid> add-comment
        if sub == "add-comment":
            if has_help_flag(sub_args):
                print("Usage: gitlab-cli issue <project> <iid> add-comment [--body <text>]", file=sys.stderr)
                print("  Omit --body to read comment from stdin (Ctrl+D to end).", file=sys.stderr)
                sys.exit(0)
            rest, flags = parse_flags(sub_args)
            return cmd_issue_add_comment(cfg, project, iid, flags["body"])

        # issue <project> <iid> update-description
        if sub == "update-description":
            if has_help_flag(sub_args):
                print("Usage: gitlab-cli issue <project> <iid> update-description --body <text>", file=sys.stderr)
                sys.exit(0)
            rest, flags = parse_flags(sub_args)
            if not flags.get("body"):
                print("Error: --body <text> is required.", file=sys.stderr)
                sys.exit(1)
            return cmd_issue_update_description(cfg, project, iid, flags["body"])

        # issue <project> <iid> close|reopen
        if sub in ("close", "reopen"):
            if has_help_flag(sub_args):
                print_help("issue")
                return
            return cmd_issue_update_state(cfg, project, iid, sub)

        # issue <project> <iid> assign <username>
        if sub == "assign":
            if not sub_args or has_help_flag(sub_args):
                print("Usage: gitlab-cli issue <project> <iid> assign <username>", file=sys.stderr)
                if not sub_args:
                    sys.exit(1)
                print_help("issue")
                return
            return cmd_issue_assign(cfg, project, iid, sub_args[0])

        # issue <project> <iid> edit-comment <id>
        if sub == "edit-comment":
            if not sub_args or has_help_flag(sub_args):
                print("Usage: gitlab-cli issue <project> <iid> edit-comment <comment-id> --body <text>", file=sys.stderr)
                sys.exit(1) if not sub_args else print_help("issue")
                return
            cmt_id = sub_args[0]
            rest, flags = parse_flags(sub_args[1:])
            return cmd_issue_update_comment(cfg, project, iid, cmt_id, flags.get("body", ""))

        # issue <project> <iid> delete
        if sub == "delete":
            if has_help_flag(sub_args):
                print_help("issue")
                return
            return cmd_issue_delete(cfg, project, iid)

        print(f"Unknown issue subcommand: {sub}", file=sys.stderr)
        print("Subcommands: comments, comment <id>, add-comment, update-description, close, reopen, assign, edit-comment, delete", file=sys.stderr)
        sys.exit(1)

    # --- unknown ---
    print(f"Unknown: {cmd}", file=sys.stderr)
    print_usage_err()
    sys.exit(1)


def main():
    """Main entry point — dispatches to sub-commands, always exits 0 on success."""
    cfg = load_config()

    # Config check — skip for setup and help
    cmd = sys.argv[1] if len(sys.argv) > 1 else None
    if cmd not in ("setup", "help", "completion", None):
        if not cfg.get("url") or not cfg.get("token"):
            print("GitLab not configured.", file=sys.stderr)
            print("  gitlab-cli setup", file=sys.stderr)
            print("  or: export GITLAB_URL=... GITLAB_API_KEY=...", file=sys.stderr)
            sys.exit(1)

    if len(sys.argv) < 2:
        print("Usage: gitlab-cli <command> [args...] [-h]")
        print("Commands: projects, search, issue, setup, help, completion")
        return

    _dispatch(cfg)


if __name__ == "__main__":
    main()