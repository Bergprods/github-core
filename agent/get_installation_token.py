"""Helper to create a GitHub App installation access token.

Usage: python agent/get_installation_token.py APP_ID PRIVATE_KEY_PATH [REPO_FULL_NAME]
Outputs the installation token to stdout.
"""

import sys
import time
import os
import requests
import jwt  # PyJWT

GITHUB_API = "https://api.github.com"


def create_jwt(app_id: str, private_key_pem: str) -> str:
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + (10 * 60), "iss": int(app_id)}
    token = jwt.encode(payload, private_key_pem, algorithm="RS256")
    # PyJWT may return bytes or str depending on version
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    return token


def get_installation_id(jwt_token: str, repo_full: str | None, owner_login: str | None = None):
    """Return installation id for the given owner or repository.

    If owner_login is provided, prefer that; otherwise derive owner from repo_full.
    """
    headers = {"Authorization": f"Bearer {jwt_token}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"{GITHUB_API}/app/installations", headers=headers)
    r.raise_for_status()
    installs = r.json()
    if not installs:
        raise RuntimeError("No installations found for the GitHub App")

    target = None
    if owner_login:
        target = owner_login
    elif repo_full:
        target = repo_full.split("/")[0]

    if target:
        for inst in installs:
            if inst.get("account", {}).get("login") == target:
                return inst["id"]

    # fallback: return first installation
    return installs[0]["id"]


def create_installation_token(jwt_token: str, installation_id: int) -> str:
    headers = {"Authorization": f"Bearer {jwt_token}", "Accept": "application/vnd.github+json"}
    url = f"{GITHUB_API}/app/installations/{installation_id}/access_tokens"
    r = requests.post(url, headers=headers)
    r.raise_for_status()
    return r.json()["token"]


def main():
    if len(sys.argv) < 3:
        print("Usage: get_installation_token.py APP_ID PRIVATE_KEY_PATH [REPO_FULL_NAME] [OWNER_LOGIN]", file=sys.stderr)
        sys.exit(2)
    app_id = sys.argv[1] or os.getenv("GH_APP_ID", "")
    key_path = sys.argv[2]
    repo_full = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "" else None
    owner_login = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] != "" else None

    # Validate app_id
    if not app_id:
        print("Error: APP_ID is empty. Make sure GH_APP_ID is set in secrets or passed as first argument.", file=sys.stderr)
        sys.exit(3)
    try:
        int(app_id)
    except Exception:
        print(f"Error: APP_ID must be a number (received: {app_id!r}).", file=sys.stderr)
        sys.exit(4)

    with open(key_path, "r", encoding="utf-8") as f:
        private_key = f.read()

    jwt_token = create_jwt(app_id, private_key)
    inst_id = get_installation_id(jwt_token, repo_full, owner_login)
    token = create_installation_token(jwt_token, inst_id)
    print(token)


if __name__ == "__main__":
    main()
