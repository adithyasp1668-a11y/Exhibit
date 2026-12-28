"""Bind a GitHub App installation to an authenticated Exhibit workspace."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, insert, select, update

from .base import need
from .github_map import REPO
from .tables import GitHubConnectionRow as Connection, GitHubGrantRow as Grant


class InstallRequest(BaseModel):
    installation_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")


class AuthorizationResult(BaseModel):
    code: str = Field(min_length=1, max_length=256)
    state: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def digest(text):
    return sha256(text.encode()).hexdigest()


def settings():
    env = os.environ
    slug = env.get("EXHIBIT_GITHUB_APP_SLUG", "")
    values = dict(slug=slug, client_id=env.get("EXHIBIT_GITHUB_CLIENT_ID"),
                  secret=env.get("EXHIBIT_GITHUB_CLIENT_SECRET"),
                  key_file=env.get("EXHIBIT_GITHUB_PRIVATE_KEY_FILE"))
    return values if all(values.values()) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) else None


def callback_url():
    origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").rstrip("/")
    url = urlsplit(origin)
    need(bool(url.hostname) and not any((url.username, url.password, url.path, url.query, url.fragment))
         and (url.scheme == "https" or url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")),
         "Configure an HTTPS frontend origin for GitHub.", 503)
    return origin + "/services"


def app_jwt(config):
    key = serialization.load_pem_private_key(Path(config["key_file"]).read_bytes(), password=None)
    need(isinstance(key, rsa.RSAPrivateKey), "GitHub App signing key must be RSA.", 503)
    now = int(time.time())
    payload = b64(json.dumps({"iat": now - 60, "exp": now + 480, "iss": config["client_id"]}).encode())
    signing = b"eyJhbGciOiJSUzI1NiJ9." + payload.encode()
    return signing.decode() + "." + b64(key.sign(signing, padding.PKCS1v15(), hashes.SHA256()))


def api_client():
    return httpx.Client(base_url="https://api.github.com", follow_redirects=False, trust_env=False,
                        timeout=5, headers={"Accept": "application/vnd.github+json",
                                            "X-GitHub-Api-Version": "2026-03-10"})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class GitHubApps:
    def __init__(self, engine):
        self.engine = engine

    def write(self):
        return self.engine.execution_options(writes=True).begin()

    def binding(self, workspace):
        with self.engine.connect() as db:
            return db.execute(select(Connection).where(Connection.workspace == workspace)).mappings().first()

    def info(self, workspace):
        config = settings()
        binding = self.binding(workspace)
        return {
            "install_url": f"https://github.com/apps/{config['slug']}/installations/new" if config else None,
            "repositories": [repo["full_name"] for repo in json.loads(binding["repositories"])] if binding else [],
        }

    def authorize(self, workspace, actor, session, installation):
        config = settings()
        need(config, "GitHub App is not configured.", 503)
        redirect = callback_url()
        nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        with self.write() as db:
            db.execute(delete(Grant).where(Grant.workspace == workspace))
            db.execute(insert(Grant).values(workspace=workspace, actor=actor, session=digest(session),
                                            digest=digest(nonce), verifier=verifier, installation=installation,
                                            expires=int(time.time()) + 600))
        params = dict(client_id=config["client_id"], redirect_uri=redirect, state=nonce,
                      code_challenge=b64(sha256(verifier.encode()).digest()), code_challenge_method="S256")
        return {"url": "https://github.com/login/oauth/authorize?" + urlencode(params)}

    def complete(self, workspace, actor, session, result):
        config = settings()
        need(config, "GitHub App is not configured.", 503)
        scope = (Grant.workspace == workspace, Grant.actor == actor, Grant.session == digest(session),
                 Grant.digest == digest(result.state))
        with self.write() as db:
            grant = db.execute(select(Grant).where(*scope)).mappings().first()
            need(grant and grant["verifier"] and grant["expires"] > time.time(),
                 "GitHub authorization expired or already used. Start again.", 409)
            db.execute(update(Grant).where(*scope).values(verifier=""))
        with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
            reply = client.post("https://github.com/login/oauth/access_token",
                                headers={"Accept": "application/json"},
                                data=dict(client_id=config["client_id"], client_secret=config["secret"],
                                          code=result.code, redirect_uri=callback_url(),
                                          code_verifier=grant["verifier"])).raise_for_status().json()
        token = reply.get("access_token")
        need(token, "GitHub declined authorization. Start again.", 403)
        installation = grant["installation"]
        with api_client() as client:
            accessible = client.get(f"/user/installations/{installation}/repositories", params={"per_page": 5},
                                    headers=bearer(token)).raise_for_status().json()
        repos = accessible["repositories"]
        need(1 <= accessible["total_count"] <= 4 and len(repos) == accessible["total_count"],
             "Select one to four repositories in the GitHub installation.", 409)
        selected = [{"id": row["id"], "full_name": row["full_name"]} for row in repos
                    if isinstance(row.get("id"), int) and re.fullmatch(REPO, row.get("full_name", ""))]
        need(len(selected) == len(repos), "GitHub returned invalid repository metadata.", 502)
        with self.write() as db:
            need(db.scalar(select(Grant.digest).where(*scope)), "GitHub connection changed. Start again.")
            previous = db.scalar(select(Connection.installation).where(Connection.installation == installation,
                                                                        Connection.workspace != workspace))
            need(previous is None, "This GitHub installation is already connected to another workspace.")
            db.execute(delete(Connection).where(Connection.workspace == workspace))
            db.execute(insert(Connection).values(workspace=workspace, installation=installation,
                                                 repositories=json.dumps(selected)))
            db.execute(delete(Grant).where(*scope))
        return self.info(workspace)

    def scan_context(self, binding):
        config = settings()
        need(config, "GitHub App is not configured.", 503)
        expected = {repo["id"] for repo in json.loads(binding["repositories"])}
        with api_client() as client:
            token = client.post(f"/app/installations/{binding['installation']}/access_tokens",
                                headers=bearer(app_jwt(config)), json={
                                    "repository_ids": sorted(expected), "permissions": {"contents": "read"},
                                }).raise_for_status().json()["token"]
            rows = client.get("/installation/repositories", params={"per_page": 5},
                              headers=bearer(token)).raise_for_status().json()["repositories"]
        names = [row["full_name"] for row in rows if row["id"] in expected and re.fullmatch(REPO, row["full_name"])]
        need(len(names) == len(expected), "GitHub repository access changed. Reconnect the installation.", 409)
        return names, token

    def disconnect(self, workspace):
        with self.write() as db:
            db.execute(delete(Grant).where(Grant.workspace == workspace))
            db.execute(delete(Connection).where(Connection.workspace == workspace))
