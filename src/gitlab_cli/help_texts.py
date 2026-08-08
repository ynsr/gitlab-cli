"""Help texts for all gitlab-cli commands."""

from gitlab_cli.filters import FILTERS

HELP = {}

HELP["main"] = """GITLAB-CLI HELP — AI-agent friendly

COMMANDS:
  projects [search] [flags]    List accessible projects
  search <params|query> [flags]  Search issues across projects
  issue <PROJECT> <IID>        Show issue detail + latest comment
  issue <PROJECT> <IID> comments   Paginated comment list (truncated text)
  issue <PROJECT> <IID> comment <ID>  Full single comment detail
  issue <PROJECT> <IID> add-comment  Add a comment
  issue <PROJECT> <IID> update-description  Update issue description (--body)
  issue <PROJECT> <IID> close|reopen  Change issue state
  issue <PROJECT> <IID> assign <USER>  Assign/reassign issue
  issue <PROJECT> <IID> edit-comment <ID>  Edit an existing comment body
  issue <PROJECT> <IID> delete  Delete issue permanently
  setup                       Configure credentials
  completion <shell>          Print a shell completion script (bash, zsh, fish)
  help                        This help text

PROJECT ref: a numeric project id OR a namespace/project path (e.g. younes/nats-test).

EXAMPLES:
  gitlab-cli projects
  gitlab-cli projects payments
  gitlab-cli search --saved my-issues --format json
  gitlab-cli search --list-filters
  gitlab-cli search 'search=payment' 'state=opened'
  gitlab-cli issue younes/nats-test 3
  gitlab-cli issue younes/nats-test 3 comments --limit 5 --desc
  gitlab-cli issue younes/nats-test 3 comment 12345
  gitlab-cli issue younes/nats-test 3 add-comment --body "Looking into this"
  gitlab-cli issue younes/nats-test 3 update-description --body "New description text"
  gitlab-cli issue younes/nats-test 3 close
  gitlab-cli issue younes/nats-test 3 assign younes
  gitlab-cli issue younes/nats-test 3 edit-comment 12345 --body "Updated comment"
  gitlab-cli completion bash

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
  gitlab-cli search --saved all 'labels=bug'
"""

HELP["issue"] = """gitlab-cli issue — show issue detail and work with issues

Usage:
  gitlab-cli issue <PROJECT> <IID>                         Show issue detail + latest comment
  gitlab-cli issue <PROJECT> <IID> comments [flags]        List paginated comments (truncated)
  gitlab-cli issue <PROJECT> <IID> comment <ID>            Show full single comment
  gitlab-cli issue <PROJECT> <IID> add-comment [--body <text>]  Add a comment
  gitlab-cli issue <PROJECT> <IID> update-description --body <text>  Update description
  gitlab-cli issue <PROJECT> <IID> close|reopen            Change issue state
  gitlab-cli issue <PROJECT> <IID> assign <username>       Assign/unassign issue
  gitlab-cli issue <PROJECT> <IID> edit-comment <ID> --body <text>  Edit a comment
  gitlab-cli issue <PROJECT> <IID> delete                  Delete issue permanently

PROJECT ref: numeric project id or namespace/project path (e.g. younes/nats-test).

Flags for 'comments' subcommand:
  --limit <N>         Comments per page (default: 5)
  --page <N>          Page number, 1-based (default: 1)
  --desc              Newest-first order
  --format <fmt>      table (default) or json

Flags for 'add-comment' subcommand:
  --body <text>       Comment body text (omit to read from stdin until Ctrl+D)

EXAMPLES:
  gitlab-cli issue 321 3                                        # detail + latest comment
  gitlab-cli issue younes/nats-test 3 comments --limit 10 --page 2 --desc
  gitlab-cli issue younes/nats-test 3 comment 54321
  gitlab-cli issue younes/nats-test 3 add-comment --body "Working on this"
  echo "Done" | gitlab-cli issue younes/nats-test 3 add-comment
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