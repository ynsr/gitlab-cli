"""Configuration loading and credential management for gitlab-cli.

Credentials are a Personal Access Token (PAT) passed via the ``GITLAB_API_KEY``
environment variable or stored (Fernet-encrypted) in ``~/.config/gitlab-cli/``.
The GitLab instance URL comes from ``GITLAB_URL`` or defaults to the company
server at ``https://git.jibit.cloud``.
"""

import json
import os
import secrets
import sys

from cryptography.fernet import Fernet

CONFIG_DIR = os.path.expanduser("~/.config/gitlab-cli")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
KEY_PATH = os.path.join(CONFIG_DIR, "secret.key")
_OLD_CONFIG_PATH = os.path.expanduser("~/.gitlab-cli.json")

DEFAULT_URL = "https://git.jibit.cloud"


# -------------------------------------------------------------------
# Encryption helpers (Fernet symmetric key stored in ~/.config/gitlab-cli/secret.key)
# -------------------------------------------------------------------

def _ensure_config_dir():
    """Create config directory with 0o700 if it doesn't exist."""
    if not os.path.exists(CONFIG_DIR):
        os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)


def _load_or_create_key():
    """Load the Fernet key from disk, or generate and store a new one."""
    _ensure_config_dir()
    if os.path.exists(KEY_PATH):
        with open(KEY_PATH, "rb") as f:
            key = f.read()
        # Validate key
        try:
            Fernet(key)
            return key
        except Exception:
            pass  # corrupted key file — regenerate
    # Generate new key
    key = Fernet.generate_key()
    with open(KEY_PATH, "wb") as f:
        f.write(key)
    os.chmod(KEY_PATH, 0o600)
    return key


def _get_cipher():
    """Return a Fernet cipher instance."""
    return Fernet(_load_or_create_key())


def encrypt_token(plaintext: str) -> str:
    """Encrypt a token string. Returns base64-encoded ciphertext."""
    if not plaintext:
        return ""
    cipher = _get_cipher()
    return cipher.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a token string. Returns plaintext."""
    if not ciphertext:
        return ""
    cipher = _get_cipher()
    return cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")


# -------------------------------------------------------------------
# Config load / save
# -------------------------------------------------------------------

def _migrate_old_config():
    """Migrate config from old ~/.gitlab-cli.json to new location."""
    if os.path.exists(_OLD_CONFIG_PATH) and not os.path.exists(CONFIG_PATH):
        try:
            with open(_OLD_CONFIG_PATH) as f:
                old = json.load(f)
        except (json.JSONDecodeError, OSError):
            return
        url = old.get("url", "")
        token = old.get("token", "")
        if url or token:
            save_config(url, token)
            # Remove old file after successful migration
            try:
                os.remove(_OLD_CONFIG_PATH)
            except OSError:
                pass


def _env_int(name, default=None):
    """Read an integer env var; unset/blank/invalid falls back to default."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        print(f"WARN: ignoring invalid {name}={raw!r} (expected integer)", file=sys.stderr)
        return default


def _env_float(name, default=None):
    """Read a float env var; unset/blank/invalid falls back to default."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        print(f"WARN: ignoring invalid {name}={raw!r} (expected number)", file=sys.stderr)
        return default


def load_config():
    """Load config from env vars or config file. Env vars take priority.

    Returns dict with keys: url, token (plaintext).
    """
    cfg = {}
    cfg["url"] = os.environ.get("GITLAB_URL")
    cfg["token"] = os.environ.get("GITLAB_API_KEY")

    # Migrate old config if present
    _migrate_old_config()

    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            file_cfg = json.load(f)
        if not cfg.get("url"):
            cfg["url"] = file_cfg.get("url", "")
        if not cfg.get("token"):
            encrypted = file_cfg.get("token_encrypted", "")
            cfg["token"] = decrypt_token(encrypted) if encrypted else file_cfg.get("token", "")

    if not cfg.get("url"):
        cfg["url"] = DEFAULT_URL
    if cfg.get("url"):
        cfg["url"] = cfg["url"].rstrip("/")

    # Network behaviour overrides (env > defaults in http.py; CLI flags > env)
    cfg["timeout"] = _env_float("GITLAB_TIMEOUT")
    cfg["retries"] = _env_int("GITLAB_RETRIES")
    cfg["retry_delay"] = _env_float("GITLAB_RETRY_DELAY")
    return cfg


def save_config(url, token):
    """Persist credentials to config file with encrypted token."""
    _ensure_config_dir()
    encrypted = encrypt_token(token) if token else ""
    config = {
        "url": url,
        "token_encrypted": encrypted,
        "token": "",  # kept empty; plaintext not persisted
    }
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
    os.chmod(CONFIG_PATH, 0o600)
    print(f"Config saved to {CONFIG_PATH}")