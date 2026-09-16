"""Flag parsing and filter construction helpers."""

import sys


def _num_flag(args, i, name, cast):
    """Cast the value after args[i] for flag `name`; exits on invalid input."""
    try:
        return cast(args[i + 1])
    except ValueError:
        print(f"Error: invalid value for {name}: {args[i + 1]!r}", file=sys.stderr)
        sys.exit(1)


def parse_flags(args, known=()):
    """
    Scan args for --limit, --page, --format, --desc, --saved, --body, --state flags,
    plus create/update flags (--project, --summary, --description, --assignee),
    plus network flags (--timeout, --retries, --retry-delay).
    known: additional flags to accept (e.g. ('--state',)).
    Returns (remaining_args, dict).
    """
    limit = 20
    page = 1
    fmt = "table"
    desc = False
    saved = []
    body = None
    state = None
    list_filters = False
    project = None
    summary = None
    description = None
    assignee = None
    yes = False
    dry_run = False
    timeout = None
    retries = None
    retry_delay = None
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--limit" and i + 1 < len(args):
            limit = int(args[i + 1])
            i += 2
        elif a == "--page" and i + 1 < len(args):
            page = int(args[i + 1])
            i += 2
        elif a == "--format" and i + 1 < len(args):
            fmt = args[i + 1]
            i += 2
        elif a == "--desc":
            desc = True
            i += 1
        elif a == "--list-filters":
            list_filters = True
            i += 1
        elif a == "--saved" and i + 1 < len(args):
            for part in args[i + 1].split(","):
                part = part.strip()
                if part:
                    saved.append(part)
            i += 2
        elif a == "--body" and i + 1 < len(args):
            body = args[i + 1]
            i += 2
        elif a == "--state" and i + 1 < len(args):
            state = args[i + 1]
            i += 2
        elif a == "--project" and i + 1 < len(args):
            project = args[i + 1]
            i += 2
        elif a == "--summary" and i + 1 < len(args):
            summary = args[i + 1]
            i += 2
        elif a == "--description" and i + 1 < len(args):
            description = args[i + 1]
            i += 2
        elif a == "--assignee" and i + 1 < len(args):
            assignee = args[i + 1]
            i += 2
        elif a in ("--yes", "--force"):
            yes = True
            i += 1
        elif a == "--dry-run":
            dry_run = True
            i += 1
        elif a == "--timeout" and i + 1 < len(args):
            timeout = _num_flag(args, i, "--timeout", float)
            i += 2
        elif a == "--retries" and i + 1 < len(args):
            retries = _num_flag(args, i, "--retries", int)
            i += 2
        elif a == "--retry-delay" and i + 1 < len(args):
            retry_delay = _num_flag(args, i, "--retry-delay", float)
            i += 2
        else:
            rest.append(a)
            i += 1
    return rest, {"limit": limit, "page": page, "format": fmt, "desc": desc, "saved": saved, "body": body, "state": state, "list_filters": list_filters, "project": project, "summary": summary, "description": description, "assignee": assignee, "yes": yes, "dry_run": dry_run, "timeout": timeout, "retries": retries, "retry_delay": retry_delay}


def network_overrides(args):
    """Extract --timeout/--retries/--retry-delay values from args (None = unset)."""
    timeout = retries = retry_delay = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--timeout" and i + 1 < len(args):
            timeout = _num_flag(args, i, "--timeout", float)
            i += 2
        elif a == "--retries" and i + 1 < len(args):
            retries = _num_flag(args, i, "--retries", int)
            i += 2
        elif a == "--retry-delay" and i + 1 < len(args):
            retry_delay = _num_flag(args, i, "--retry-delay", float)
            i += 2
        else:
            i += 1
    return {"timeout": timeout, "retries": retries, "retry_delay": retry_delay}


def apply_network_overrides(cfg, overrides):
    """Return a copy of cfg with non-None network overrides merged in (flags > env)."""
    merged = dict(cfg)
    merged.update({k: v for k, v in overrides.items() if v is not None})
    return merged


def has_help_flag(args):
    """Check if --help or -h is in args."""
    return "--help" in args or "-h" in args


def build_params(saved_filters, raw_parts, base=None):
    """Build GitLab issue search params from saved filter names and raw key=value pairs."""
    from gitlab_cli.filters import combine_filters

    params = dict(base or {})
    if saved_filters:
        params.update(combine_filters(saved_filters))
    if raw_parts:
        for part in raw_parts:
            if "=" in part:
                k, v = part.split("=", 1)
                params[k.strip()] = v.strip()
            else:
                params["search"] = params.get("search", "") + " " + part
        params["search"] = params.get("search", "").strip()
    return params