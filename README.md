# gitlab-cli

Query, list, and interact with GitLab issues from the terminal. A GitLab counterpart to
[`jira-cli`](https://github.com/ynsr/jira-cli) — same command style, adapted to the GitLab
REST API v4.

## Features

- **projects** — list accessible projects
- **search** — search issues across projects with saved filters or raw `key=value` params
- **issue** — view issue detail, list/add/edit comments, update description, close/reopen,
  assign, and delete issues
- **setup** — interactive credential configuration
- **completion** — bash / zsh / fish shell completions
- `--format json` for machine-readable output (AI-agent friendly)

## Install

```bash
pip install .
# or, for development:
uv sync --extra test
```

## Configuration

Credentials are a GitLab Personal Access Token (PAT). Configure them interactively:

```bash
gitlab-cli setup
```

or via environment variables (these take priority):

```bash
export GITLAB_URL=https://git.jibit.cloud   # default if unset
export GITLAB_API_KEY=glpat-xxxxxxxxxxxxxxxx
```

The token is stored Fernet-encrypted in `~/.config/gitlab-cli/config.json` (chmod 600).

## Usage

```bash
gitlab-cli projects
gitlab-cli projects payments --limit 10

gitlab-cli search --saved my-issues --format json
gitlab-cli search --list-filters
gitlab-cli search 'search=payment' 'state=opened'

gitlab-cli issue younes/nats-test 3
gitlab-cli issue younes/nats-test 3 comments --limit 5 --desc
gitlab-cli issue younes/nats-test 3 comment 12345
gitlab-cli issue younes/nats-test 3 add-comment --body "Looking into this"
gitlab-cli issue younes/nats-test 3 update-description --body "New description text"
gitlab-cli issue younes/nats-test 3 close
gitlab-cli issue younes/nats-test 3 reopen
gitlab-cli issue younes/nats-test 3 assign younes
gitlab-cli issue younes/nats-test 3 edit-comment 12345 --body "Updated comment"
gitlab-cli issue younes/nats-test 3 delete

gitlab-cli completion bash
```

`<PROJECT>` is a numeric project id or a `namespace/project` path (e.g. `younes/nats-test`).

## Tests

```bash
uv run pytest            # unit tests + coverage (fail_under 80%)
uv run pytest -m e2e     # live e2e against GITLAB_URL using GITLAB_API_KEY
```

The e2e suite is marked `e2e` and is skipped unless `GITLAB_API_KEY` is set. It creates a
throwaway issue in a configurable project (`GITLAB_E2E_PROJECT`, default `younes/nats-test`),
exercises the full issue lifecycle, and cleans up after itself.

## License

MIT
