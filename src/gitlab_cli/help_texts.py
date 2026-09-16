"""Help texts for all gitlab-cli commands."""

from gitlab_cli.filters import FILTERS

HELP = {}

HELP["main"] = """GITLAB-CLI HELP — AI-agent friendly

COMMANDS:
  projects [search] [flags]    List accessible projects
  search <params|query> [flags]  Search issues across projects
  create                      Create a new issue
  issue <PROJECT> <IID>        Show issue detail + latest comment
  issue <PROJECT> <IID> comments   Paginated comment list (truncated text)
  issue <PROJECT> <IID> comment <ID>  Full single comment detail
  issue <PROJECT> <IID> add-comment  Add a comment
  issue <PROJECT> <IID> update  Update summary/description/assignee
  issue <PROJECT> <IID> close|reopen  Change issue state
  issue <PROJECT> <IID> edit-comment <ID> --body <text> [--yes]  Edit comment body (--yes to confirm, --dry-run to preview)
  issue <PROJECT> <IID> delete [--yes]  Delete issue permanently (--yes to confirm, --dry-run to preview)
  setup                       Configure credentials
  completion <shell>          Print a shell completion script (bash, zsh, fish)
  completion install [shell] [--rcfile FILE] [--yes]
                              Install the eval line into your rc file (idempotent)
  help                        This help text

GLOBAL FLAGS:
  -h/--help                   Help (per command too)
  --version                   Print version and exit
  --timeout <S>               Request timeout in seconds (default 30; env GITLAB_TIMEOUT)
  --retries <N>               Retry attempts on transient errors (default 2; env GITLAB_RETRIES)
  --retry-delay <S>           Base retry delay, exponential backoff (default 1.0; env GITLAB_RETRY_DELAY)

PROJECT ref: a numeric project id OR a namespace/project path (e.g. younes/nats-test).

EXAMPLES:
  gitlab-cli projects
  gitlab-cli projects payments
  gitlab-cli search --saved my-issues --format json
  gitlab-cli search --list-filters
  gitlab-cli search 'search=payment' 'state=opened'
  gitlab-cli create --project younes/nats-test --summary "New issue"
  gitlab-cli issue younes/nats-test 3
  gitlab-cli issue younes/nats-test 3 comments --limit 5 --desc
  gitlab-cli issue younes/nats-test 3 comment 12345
  gitlab-cli issue younes/nats-test 3 add-comment --body "Looking into this"
  gitlab-cli issue younes/nats-test 3 update --description "New body" --assignee younes
  gitlab-cli issue younes/nats-test 3 close
  gitlab-cli issue younes/nats-test 3 edit-comment 12345 --body "Updated comment" --yes
  gitlab-cli issue younes/nats-test 3 delete --yes
  gitlab-cli issue younes/nats-test 3 delete --dry-run
  gitlab-cli completion bash
  gitlab-cli completion install

AI USAGE:
  issues = run("gitlab-cli search --saved my-issues --limit 5 --format json")
  detail = run("gitlab-cli issue younes/nats-test 3")
  cmts   = run("gitlab-cli issue younes/nats-test 3 comments --limit 3 --format json")

Run 'gitlab-cli <command> -h' for per-command help with examples.
"""

HELP["search"] = """gitlab-cli search — search issues across accessible projects

Usage:
  gitlab-cli search [key=value ...] [--saved <filter>] [--limit N] [--page N] [--format <table|json>]
  gitlab-cli search --list-filters                 List saved filters with param maps
  gitlab-cli search --saved <name> [<name>...]     Run saved filters (merged)

Args:
  <key=value>         GitLab issue-search params, e.g. search=foo, state=opened,
                      scope=assigned_to_me, labels=bug, order_by=updated_at
  --saved <filter>    Merge a predefined filter (repeatable, comma-separated)
  --list-filters      List all saved filters and exit
  --limit <N>         Max results (default: 20)
  --page <N>          Page number, 1-based (default: 1)
  --format <fmt>      Output: table (default) or json

Available --saved filters:
""" + "\n".join(f"  {n:20} {v['desc']}" for n, v in sorted(FILTERS.items())) + """

EXAMPLES:
  gitlab-cli search 'search=payment' 'state=opened'
  gitlab-cli search --list-filters
  gitlab-cli search --saved my-issues --limit 10 --format json
"""

HELP["issue"] = """gitlab-cli issue — show issue detail and work with issues

Usage:
  gitlab-cli issue <PROJECT> <IID>                         Show issue detail + latest comment
  gitlab-cli issue <PROJECT> <IID> comments [flags]        List paginated comments (truncated)
  gitlab-cli issue <PROJECT> <IID> comment <ID>            Show full single comment
  gitlab-cli issue <PROJECT> <IID> add-comment [--body <text>]  Add a comment
  gitlab-cli issue <PROJECT> <IID> update [flags]          Update summary/description/assignee
  gitlab-cli issue <PROJECT> <IID> close|reopen            Change issue state
  gitlab-cli issue <PROJECT> <IID> edit-comment <ID> --body <text> [--yes]  Edit a comment (--yes to confirm, --dry-run to preview)
  gitlab-cli issue <PROJECT> <IID> delete [--yes]  Delete issue permanently (--yes to confirm, --dry-run to preview)

PROJECT ref: numeric project id or namespace/project path (e.g. younes/nats-test).

Flags for 'comments' subcommand:
  --limit <N>         Comments per page (default: 5)
  --page <N>          Page number, 1-based (default: 1)
  --desc              Newest-first order
  --format <fmt>      table (default) or json

Flags for 'add-comment' subcommand:
  --body <text>       Comment body text (omit to read from stdin until Ctrl+D)

Flags for 'update' subcommand:
  --summary <text>    New title/summary
  --description <text>  New description (plain text)
  --assignee <user>   New assignee (by username; empty string to unassign)

Flags for 'edit-comment' subcommand:
  --body <text>       Replacement comment body (required)
  --yes               Confirm the overwrite (required to execute)
  --dry-run           Print what would be sent without touching the API

Flags for 'delete' subcommand:
  --yes               Confirm permanent deletion (required to execute)
  --dry-run           Print the DELETE call without touching the API

EXAMPLES:
  gitlab-cli issue 321 3                                        # detail + latest comment
  gitlab-cli issue younes/nats-test 3 comments --limit 10 --page 2 --desc
  gitlab-cli issue younes/nats-test 3 comment 54321
  gitlab-cli issue younes/nats-test 3 add-comment --body "Working on this"
  gitlab-cli issue younes/nats-test 3 update --summary "New title" --assignee younes
  gitlab-cli issue younes/nats-test 3 edit-comment 54321 --body "Rewritten" --dry-run
  gitlab-cli issue younes/nats-test 3 edit-comment 54321 --body "Rewritten" --yes
  gitlab-cli issue younes/nats-test 3 delete --dry-run
  gitlab-cli issue younes/nats-test 3 delete --yes
  echo "Done" | gitlab-cli issue younes/nats-test 3 add-comment
"""

HELP["create"] = """gitlab-cli create — create a new issue

Usage:
  gitlab-cli create --project <PROJECT> --summary "<text>" [flags]

Required:
  --project <PROJECT>     Project ref: numeric id or namespace/project path (e.g. younes/nats-test)
  --summary "<text>"      Issue title/summary

Optional:
  --description "<text>"  Issue description (plain text)
  --assignee <user>       Assignee username (empty string to leave unassigned)
  --format <fmt>          Output: table (default) or json

EXAMPLES:
  gitlab-cli create --project younes/nats-test --summary "Fix login bug" --assignee younes
  gitlab-cli create --project younes/nats-test --summary "Write docs" --description "Add README" --format json
"""

HELP["projects"] = """gitlab-cli projects — list accessible GitLab projects

Usage:
  gitlab-cli projects [search] [--limit N] [--format <table|json>]

Output: table with ID, Path, Default branch columns.

EXAMPLE:
  gitlab-cli projects
  gitlab-cli projects payments --limit 10
"""

HELP["setup"] = """gitlab-cli setup — configure GitLab credentials

Usage:
  gitlab-cli setup

Prompts for GitLab URL and API token (Personal Access Token).
Saves to ~/.config/gitlab-cli/config.json (chmod 600, token Fernet-encrypted).
Can be overridden by env vars: GITLAB_URL, GITLAB_API_KEY.

EXAMPLE:
  gitlab-cli setup
"""


def print_help(topic="main"):
    """Print help text for a topic."""
    text = HELP.get(topic, HELP["main"])
    print(text.strip())