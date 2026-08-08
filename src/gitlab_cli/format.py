"""Formatting helpers for gitlab-cli output."""

from datetime import datetime

COMMENT_TRUNCATE = 250  # chars for AI-agent-friendly truncated comment text


def fmt_date(iso_str):
    """Format ISO date to human-readable."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return iso_str[:10] if iso_str else ""


def state_badge(name):
    """ANSI-colorize GitLab issue state."""
    colors = {
        "opened": "\033[38;5;39m",
        "closed": "\033[38;5;76m",
        "merged": "\033[38;5;141m",
        "locked": "\033[38;5;196m",
    }
    color = colors.get(name, "\033[0m")
    return f"{color}{name}\033[0m"


def labels_text(labels):
    """Render a GitLab labels list to a compact colored string."""
    if not labels:
        return ""
    return " ".join(f"\033[38;5;208m[{l}]\033[0m" for l in labels)


def truncate(text, maxlen=COMMENT_TRUNCATE):
    """Truncate text to maxlen chars, appending \u2026 if cut."""
    if not text:
        return ""
    text = text.strip()
    if len(text) <= maxlen:
        return text
    return text[:maxlen].rsplit(" ", 1)[0] + " \u2026"