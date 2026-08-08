"""Saved filter definitions and combination logic for GitLab issue search.

Unlike Jira's JQL, GitLab searches with query parameters. Each saved filter
maps to a dict of GitLab issue-search params that are merged together.
"""

import sys

FILTER_ALIASES = {
    "my": "my-issues",  # backward compat
}

FILTERS = {
    "my-issues": {
        "params": {"scope": "assigned_to_me", "state": "opened"},
        "desc": "Issues assigned to you, open",
    },
    "opened": {
        "params": {"state": "opened"},
        "desc": "All open issues",
    },
    "closed": {
        "params": {"state": "closed"},
        "desc": "All closed issues",
    },
    "all": {
        "params": {"state": "all"},
        "desc": "All issues (any state)",
    },
    "assigned": {
        "params": {"scope": "assigned_to_me", "state": "all"},
        "desc": "All issues assigned to you",
    },
    "recent": {
        "params": {"order_by": "updated_at", "sort": "desc"},
        "desc": "Recently updated issues",
    },
}


def resolve_filter(name):
    """Resolve a filter name, following aliases. Returns canonical name or None."""
    n = name.strip()
    if n in FILTERS:
        return n
    if n in FILTER_ALIASES:
        return FILTER_ALIASES[n]
    return None


def combine_filters(names):
    """
    Given a list of filter name strings (each may contain +), merge their params.
    Later filters override earlier ones for conflicting keys.
    """
    merged = {}
    for raw in names:
        for part in raw.split("+"):
            part = part.strip()
            fn = resolve_filter(part)
            if not fn or fn not in FILTERS:
                print(f"Unknown filter: {part}", file=sys.stderr)
                print(f"Available: {', '.join(sorted(FILTERS.keys()))}", file=sys.stderr)
                sys.exit(1)
            merged.update(FILTERS[fn]["params"])
    return merged