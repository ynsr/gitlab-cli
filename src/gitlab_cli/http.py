"""HTTP helpers for the GitLab REST API (v4)."""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request


def auth_header(cfg):
    """Return the PRIVATE-TOKEN header used for GitLab API auth."""
    return {"PRIVATE-TOKEN": cfg["token"]}


def _request(cfg, method, path, data=None, params=None):
    """Generic request to the GitLab REST API v4."""
    url = f"{cfg['url']}/api/v4/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)

    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=auth_header(cfg), method=method)
    req.add_header("Accept", "application/json")
    if body is not None:
        req.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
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
        print(f"ERROR {e.code}: {msg}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"ERROR: {e.reason}", file=sys.stderr)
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