"""HTTP helpers for the GitLab REST API (v4)."""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_TIMEOUT = 30
DEFAULT_RETRIES = 2
DEFAULT_RETRY_DELAY = 1.0


def auth_header(cfg):
    """Return the PRIVATE-TOKEN header used for GitLab API auth."""
    return {"PRIVATE-TOKEN": cfg["token"]}


def _cfg_val(cfg, key, default):
    """Read a network setting from cfg; None/blank falls back to the default."""
    val = cfg.get(key)
    if val is None or val == "":
        return default
    return val


def _warn_retry(reason, attempt, retries, retry_delay):
    delay = retry_delay * (2 ** attempt)
    print(f"WARN: {reason} (attempt {attempt + 1}/{retries + 1}), retrying in {delay:g}s", file=sys.stderr)


def _request(cfg, method, path, data=None, params=None):
    """Generic request to the GitLab REST API v4.

    Timeout and retry behaviour come from cfg keys 'timeout' (seconds),
    'retries' (attempts after the first), and 'retry_delay' (base seconds).
    Transient failures (connection errors, timeouts, HTTP 5xx) are retried
    with exponential backoff: retry_delay * 2**attempt. 4xx errors are not
    retried.
    """
    timeout = _cfg_val(cfg, "timeout", DEFAULT_TIMEOUT)
    retries = max(0, int(_cfg_val(cfg, "retries", DEFAULT_RETRIES)))
    retry_delay = float(_cfg_val(cfg, "retry_delay", DEFAULT_RETRY_DELAY))

    url = f"{cfg['url']}/api/v4/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)

    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=auth_header(cfg), method=method)
    req.add_header("Accept", "application/json")
    if body is not None:
        req.add_header("Content-Type", "application/json")

    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 204 or not resp.readable():
                    return {}
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            try:
                err = json.loads(body)
                msg = err.get("message", err.get("error", [str(e)]))
                if isinstance(msg, list):
                    msg = "; ".join(str(m) for m in msg)
            except json.JSONDecodeError:
                msg = body or str(e)
            if e.code >= 500 and attempt < retries:
                _warn_retry(e.code, attempt, retries, retry_delay)
                time.sleep(retry_delay * (2 ** attempt))
                continue
            print(f"ERROR {e.code}: {msg}", file=sys.stderr)
            sys.exit(1)
        except (urllib.error.URLError, TimeoutError) as e:
            reason = getattr(e, "reason", e)
            if attempt < retries:
                _warn_retry(reason, attempt, retries, retry_delay)
                time.sleep(retry_delay * (2 ** attempt))
                continue
            print(f"ERROR: {reason}", file=sys.stderr)
            sys.exit(1)


def project_ref(project):
    """URL-encode a project path (namespace/project) for use in an API path segment."""
    return urllib.parse.quote(project, safe="")


def gitlab_get(cfg, path, params=None):
    """GET request to the GitLab REST API v4."""
    return _request(cfg, "GET", path, params=params)


def gitlab_post(cfg, path, data, params=None):
    """POST JSON data to the GitLab REST API v4."""
    return _request(cfg, "POST", path, data=data, params=params)


def gitlab_put(cfg, path, data, params=None):
    """PUT JSON data to the GitLab REST API v4."""
    return _request(cfg, "PUT", path, data=data, params=params)


def gitlab_delete(cfg, path, params=None):
    """DELETE request to the GitLab REST API v4."""
    return _request(cfg, "DELETE", path, params=params)