"""Flag parsing and filter construction helpers."""


def parse_flags(args, known=()):
    """
    Scan args for --limit, --page, --format, --desc, --saved, --body, --state flags.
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
        else:
            rest.append(a)
            i += 1
    return rest, {"limit": limit, "page": page, "format": fmt, "desc": desc, "saved": saved, "body": body, "state": state, "list_filters": list_filters}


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