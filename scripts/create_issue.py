"""
Create a GitHub issue in the repository defined by GITHUB_REPOSITORY using GITHUB_APP_TOKEN.
Usage:
  - Ensure GITHUB_APP_TOKEN is exported in your shell (or in .env) and valid.
  - Ensure GITHUB_REPOSITORY is set in .env or env (format: owner/repo)
  - Run: python scripts/create_issue.py --title "My issue" --body "Details"

Dependencies:
  pip install requests python-dotenv
"""

import os
import sys
import argparse
import json
try:
    import requests
    from dotenv import load_dotenv
except Exception as exc:
    print("Missing dependency:", exc)
    print("Install: pip install requests python-dotenv")
    sys.exit(1)

load_dotenv()

REPO = os.getenv('GITHUB_REPOSITORY')
TOKEN = os.getenv('GITHUB_APP_TOKEN') or os.getenv('GITHUB_TOKEN')

parser = argparse.ArgumentParser()
parser.add_argument('--title', default='Test issue from script')
parser.add_argument('--body', default='This issue was created by scripts/create_issue.py using an app installation token')
args = parser.parse_args()

if not REPO:
    print('GITHUB_REPOSITORY not set in env or .env')
    sys.exit(1)
if not TOKEN:
    print('No GITHUB_APP_TOKEN or GITHUB_TOKEN in env. Obtain a token and set it as env var GITHUB_APP_TOKEN')
    sys.exit(1)

url = f'https://api.github.com/repos/{REPO}/issues'
headers = {
    'Authorization': f'token {TOKEN}',
    'Accept': 'application/vnd.github+json'
}
payload = {'title': args.title, 'body': args.body}
resp = requests.post(url, headers=headers, json=payload)

if resp.ok:
    data = resp.json()
    print('Created issue:', data.get('html_url'))
else:
    print('Failed to create issue', resp.status_code)
    try:
        print(resp.json())
    except Exception:
        print(resp.text)
    sys.exit(1)
