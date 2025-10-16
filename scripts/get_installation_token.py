"""
Script: get_installation_token.py
Generates a JWT for a GitHub App private key and exchanges it for an installation access token.

Usage:
  1) Fill `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, and `GITHUB_PRIVATE_KEY_PATH` in your local `.env`.
  2) Run: python scripts/get_installation_token.py

This script does NOT store tokens in the repo. It prints the installation token to stdout.

Dependencies:
  pip install pyjwt[crypto] requests python-dotenv

Security:
  - Keep your private key file outside the repo and ensure it's listed in `.gitignore`.
  - Do not commit tokens.
"""

import time
import os
import sys
import json
import argparse

try:
    import jwt
    import requests
    from dotenv import load_dotenv
except Exception as exc:
    print("Missing dependency:", exc)
    print("Install dependencies: pip install pyjwt[crypto] requests python-dotenv")
    sys.exit(1)

load_dotenv()

APP_ID = os.getenv("GITHUB_APP_ID")
INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID")
PRIVATE_KEY_PATH = os.getenv("GITHUB_PRIVATE_KEY_PATH")

if not APP_ID or not INSTALLATION_ID or not PRIVATE_KEY_PATH:
    print("Please set GITHUB_APP_ID, GITHUB_INSTALLATION_ID and GITHUB_PRIVATE_KEY_PATH in your .env")
    sys.exit(1)

if not os.path.exists(PRIVATE_KEY_PATH):
    print(f"Private key not found at {PRIVATE_KEY_PATH}")
    sys.exit(1)

# Build JWT
now = int(time.time())
payload = {
    "iat": now - 60,
    "exp": now + (9 * 60),  # expire in 9 minutes
    "iss": APP_ID,
}

with open(PRIVATE_KEY_PATH, "rb") as f:
    private_key = f.read()

jwt_token = jwt.encode(payload, private_key, algorithm="RS256")

headers = {
    "Authorization": f"Bearer {jwt_token}",
    "Accept": "application/vnd.github+json",
}

url = f"https://api.github.com/app/installations/{INSTALLATION_ID}/access_tokens"
resp = requests.post(url, headers=headers)

# Diagnostic: verify JWT can access /app (helps confirm APP_ID and key are correct)
app_resp = requests.get("https://api.github.com/app", headers=headers)
if app_resp.ok:
    try:
        app_info = app_resp.json()
        print("Verified app info:", json.dumps({"id": app_info.get("id"), "slug": app_info.get("slug")}, indent=2))
    except Exception:
        print("Verified app (couldn't parse JSON)")
else:
    print("Failed to verify app with JWT. Status:", app_resp.status_code)
    try:
        print(app_resp.json())
    except Exception:
        print(app_resp.text)
    print("Common causes: wrong GITHUB_APP_ID in .env, wrong private key, or key not for this app.")
    sys.exit(1)

if not INSTALLATION_ID:
    # If no installation id provided, list installations for the app so user can pick one
    inst_resp = requests.get("https://api.github.com/app/installations", headers=headers)
    if inst_resp.ok:
        try:
            print("Installations for this app:")
            print(json.dumps(inst_resp.json(), indent=2))
        except Exception:
            print(inst_resp.text)
    else:
        print("Failed to list installations:", inst_resp.status_code)
        try:
            print(inst_resp.json())
        except Exception:
            print(inst_resp.text)
    print("Set GITHUB_INSTALLATION_ID in your .env to one of the installation 'id' values above and re-run.")
    sys.exit(1)

url = f"https://api.github.com/app/installations/{INSTALLATION_ID}/access_tokens"
resp = requests.post(url, headers=headers)

if not resp.ok:
    print("Failed to get installation token:", resp.status_code)
    try:
        print(resp.json())
    except Exception:
        print(resp.text)
    # Additional diagnostic: get installation details
    inst_check = requests.get(f"https://api.github.com/app/installations/{INSTALLATION_ID}", headers=headers)
    print("Installation check status:", inst_check.status_code)
    try:
        print(inst_check.json())
    except Exception:
        print(inst_check.text)
    print("If installation returns 404 here, the installation id is invalid for this app or the app isn't installed there.")
    sys.exit(1)

data = resp.json()
print(json.dumps({"token": data.get("token"), "expires_at": data.get("expires_at")}, indent=2))
