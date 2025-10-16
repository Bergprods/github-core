"""
create_issue_with_app.py
Generates a JWT with the GitHub App private key, exchanges it for an installation token,
and creates an issue in the repository specified by GITHUB_REPOSITORY.

Usage:
  - Ensure GITHUB_APP_ID, GITHUB_INSTALLATION_ID, and GITHUB_PRIVATE_KEY_PATH are set in your local .env
  - Optionally set GITHUB_REPOSITORY (owner/repo). If not set, script exits.
  - Run: python scripts/create_issue_with_app.py --title "Title" --body "Body"

Dependencies:
  pip install pyjwt[crypto] requests python-dotenv
"""

import os
import sys
import time
import json
import argparse

try:
    import jwt
    import requests
    from dotenv import load_dotenv
except Exception as exc:
    print("Missing dependency:", exc)
    print("Install: pip install pyjwt[crypto] requests python-dotenv")
    sys.exit(1)

load_dotenv()

APP_ID = os.getenv("GITHUB_APP_ID")
INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID")
PRIVATE_KEY_PATH = os.getenv("GITHUB_PRIVATE_KEY_PATH")
REPO = os.getenv("GITHUB_REPOSITORY")

parser = argparse.ArgumentParser()
parser.add_argument('--title', default='Test issue from app')
parser.add_argument('--body', default='Created by scripts/create_issue_with_app.py')
parser.add_argument('--project-id', help='GraphQL project v2 node id (e.g. PRKV...)')
parser.add_argument('--project-owner', help='Owner/org to list projects for (defaults to GITHUB_OWNER or repo owner)')
args = parser.parse_args()

if not APP_ID or not INSTALLATION_ID or not PRIVATE_KEY_PATH:
    print("Please set GITHUB_APP_ID, GITHUB_INSTALLATION_ID and GITHUB_PRIVATE_KEY_PATH in your .env")
    sys.exit(1)
if not REPO:
    print("Please set GITHUB_REPOSITORY in .env (owner/repo)")
    sys.exit(1)
if not os.path.exists(PRIVATE_KEY_PATH):
    print(f"Private key not found at {PRIVATE_KEY_PATH}")
    sys.exit(1)

# Create JWT
now = int(time.time())
payload = {"iat": now - 60, "exp": now + 9*60, "iss": APP_ID}
with open(PRIVATE_KEY_PATH, 'rb') as f:
    private_key = f.read()
try:
    jwt_token = jwt.encode(payload, private_key, algorithm='RS256')
except Exception as e:
    print('Failed to sign JWT:', e)
    sys.exit(1)

headers = { 'Authorization': f'Bearer {jwt_token}', 'Accept': 'application/vnd.github+json' }
# Verify app
app_resp = requests.get('https://api.github.com/app', headers=headers)
if not app_resp.ok:
    print('Failed to verify app with JWT:', app_resp.status_code)
    try:
        print(app_resp.json())
    except Exception:
        print(app_resp.text)
    sys.exit(1)

# Exchange for installation token
token_url = f'https://api.github.com/app/installations/{INSTALLATION_ID}/access_tokens'
resp = requests.post(token_url, headers=headers)
if not resp.ok:
    print('Failed to get installation token:', resp.status_code)
    try:
        print(resp.json())
    except Exception:
        print(resp.text)
    sys.exit(1)

token = resp.json().get('token')
if not token:
    print('No token in response')
    print(resp.json())
    sys.exit(1)

# Create issue
issue_url = f'https://api.github.com/repos/{REPO}/issues'
issue_headers = { 'Authorization': f'token {token}', 'Accept': 'application/vnd.github+json' }
payload = { 'title': args.title, 'body': args.body }
issue_resp = requests.post(issue_url, headers=issue_headers, json=payload)
if issue_resp.ok:
    data = issue_resp.json()
    print('Created issue:', data.get('html_url'))
else:
    print('Failed to create issue', issue_resp.status_code)
    try:
        print(issue_resp.json())
    except Exception:
        print(issue_resp.text)
    sys.exit(1)
    
# If project handling requested, either use provided project-id or list projects and ask user to pick
project_id = args.project_id
if not project_id:
    # determine owner/org to list projects for
    owner = args.project_owner or os.getenv('GITHUB_OWNER')
    if not owner:
        # try to extract owner from REPO
        try:
            owner = REPO.split('/')[0]
        except Exception:
            owner = None

    if owner:
        # query ProjectsV2 for the organization/user
        graphql_url = 'https://api.github.com/graphql'
        gql_headers = {'Authorization': f'bearer {token}', 'Accept': 'application/vnd.github+json'}
        query = '''
        query($login: String!) {
          organization(login: $login) { projectsV2(first: 50) { nodes { id title url } } }
          user(login: $login) { projectsV2(first: 50) { nodes { id title url } } }
        }
        '''
        vars = {'login': owner}
        gql_resp = requests.post(graphql_url, headers=gql_headers, json={'query': query, 'variables': vars})
        if gql_resp.ok:
            try:
                j = gql_resp.json()
                # prefer organization projects, fallback to user projects
                nodes = []
                org = j.get('data', {}).get('organization')
                if org and org.get('projectsV2') and org['projectsV2'].get('nodes'):
                    nodes = org['projectsV2']['nodes']
                else:
                    user = j.get('data', {}).get('user')
                    if user and user.get('projectsV2') and user['projectsV2'].get('nodes'):
                        nodes = user['projectsV2']['nodes']

                if nodes:
                    # interactive selection if tty
                    if sys.stdin.isatty():
                        print('Available ProjectsV2 for', owner)
                        for i, p in enumerate(nodes, start=1):
                            print(f"{i}) {p.get('title')} - {p.get('id')} - {p.get('url')}")
                        choice = input('Select project number to add the issue to (or Enter to skip): ').strip()
                        if choice:
                            try:
                                idx = int(choice) - 1
                                project_id = nodes[idx].get('id')
                            except Exception:
                                print('Invalid selection, skipping project add')
                    else:
                        print('Found ProjectsV2 for', owner, ':')
                        for p in nodes:
                            print(p.get('title'), p.get('id'), p.get('url'))
                        print('Run script with --project-id <id> to add the issue to one of these projects')
                else:
                    print('No ProjectsV2 found for', owner)
            except Exception:
                print('Failed to parse GraphQL response for projects')
        else:
            print('Failed to query ProjectsV2:', gql_resp.status_code)
            try:
                print(gql_resp.json())
            except Exception:
                print(gql_resp.text)
    else:
        print('No owner/org specified to list projects for; provide --project-id or --project-owner')

if project_id:
    # Add the created issue to the Project V2 via GraphQL
    issue_node_id = data.get('node_id')
    if not issue_node_id:
        print('Issue node_id not found; cannot add to project')
        sys.exit(0)

    graphql_url = 'https://api.github.com/graphql'
    gql_headers = {'Authorization': f'bearer {token}', 'Accept': 'application/vnd.github+json'}
    mutation = '''
    mutation($projectId: ID!, $contentId: ID!) {
      addProjectV2ItemById(input: {projectId: $projectId, contentId: $contentId}) {
        item { id }
      }
    }
    '''
    vars = {'projectId': project_id, 'contentId': issue_node_id}
    gql_resp = requests.post(graphql_url, headers=gql_headers, json={'query': mutation, 'variables': vars})
    if gql_resp.ok:
        try:
            jr = gql_resp.json()
            if jr.get('errors'):
                print('Failed to add to project:', jr['errors'])
            else:
                print('Added issue to project:', project_id)
        except Exception:
            print('Added to project, but could not parse response')
    else:
        print('Failed GraphQL request to add item to project:', gql_resp.status_code)
        try:
            print(gql_resp.json())
        except Exception:
            print(gql_resp.text)
