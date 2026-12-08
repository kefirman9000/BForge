"""Etsy Open API v3: connect your shop (OAuth 2 + PKCE) and create draft
digital-download listings from a finished book. Listings stay drafts so you
review and publish them on Etsy yourself."""
import base64
import hashlib
import json
import mimetypes
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import GITHUB_REPO, store

API = "https://api.etsy.com/v3/application"
AUTH_URL = "https://www.etsy.com/oauth/connect"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
SCOPES = "listings_r listings_w shops_r"


def callback_url():
    owner, repo = GITHUB_REPO.split("/")
    return f"https://{owner.lower()}.github.io/{repo}/etsy-callback.html"


class EtsyError(RuntimeError):
    pass


def _tokens_path():
    return os.path.join(store.app_dir(), "etsy_tokens.json")


def load_tokens():
    try:
        with open(_tokens_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_tokens(t):
    with open(_tokens_path(), "w", encoding="utf-8") as f:
        json.dump(t, f)


def disconnect():
    try:
        os.remove(_tokens_path())
    except OSError:
        pass


# ---------------------------------------------------------------------
# OAuth (PKCE)
# ---------------------------------------------------------------------
def start_auth(keystring):
    """Returns (url_to_open, pending_state). Keep pending_state for finish_auth."""
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    q = urllib.parse.urlencode({"response_type": "code", "client_id": keystring, "redirect_uri": callback_url(),
                                "scope": SCOPES, "state": state, "code_challenge": challenge,
                                "code_challenge_method": "S256"}, quote_via=urllib.parse.quote)
    return f"{AUTH_URL}?{q}", {"verifier": verifier, "state": state}


def parse_code(text):
    """Accepts the code itself or the whole callback URL."""
    text = text.strip()
    if "code=" in text:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(text).query or text.split("?", 1)[-1])
        return (qs.get("code") or [""])[0], (qs.get("state") or [""])[0]
    return text, ""


def finish_auth(keystring, pending, pasted):
    code, state = parse_code(pasted)
    if not code:
        raise EtsyError("No code found - paste the code (or the whole address) from the Etsy page.")
    if state and state != pending["state"]:
        raise EtsyError("This code belongs to an older sign-in attempt. Press Connect again.")
    data = _form_post(TOKEN_URL, {"grant_type": "authorization_code", "client_id": keystring,
                                  "redirect_uri": callback_url(), "code": code,
                                  "code_verifier": pending["verifier"]})
    toks = {"access_token": data["access_token"], "refresh_token": data["refresh_token"],
            "expires": time.time() + int(data.get("expires_in", 3600)) - 60,
            "user_id": data["access_token"].split(".")[0]}
    save_tokens(toks)
    return toks


def _form_post(url, fields, headers=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})})
    return _send(req)


def _send(req):
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="ignore")
        try:
            msg = json.loads(msg).get("error") or msg
        except Exception:
            pass
        raise EtsyError(f"Etsy said ({e.code}): {str(msg)[:300]}") from None
    except urllib.error.URLError as e:
        raise EtsyError(f"Can't reach Etsy: {e.reason}") from None


# ---------------------------------------------------------------------
class Etsy:
    def __init__(self, keystring, secret):
        if not keystring or not secret:
            raise EtsyError("Add your Etsy app keystring and shared secret in Settings first.")
        self.key, self.secret = keystring.strip(), secret.strip()
        self.t = load_tokens()
        if not self.t:
            raise EtsyError("Etsy isn't connected yet - press 'Connect Etsy' in Settings.")

    def _token(self):
        if time.time() > self.t.get("expires", 0):
            data = _form_post(TOKEN_URL, {"grant_type": "refresh_token", "client_id": self.key,
                                          "refresh_token": self.t["refresh_token"]})
            self.t.update(access_token=data["access_token"], refresh_token=data["refresh_token"],
                          expires=time.time() + int(data.get("expires_in", 3600)) - 60)
            save_tokens(self.t)
        return self.t["access_token"]

    def _headers(self):
        return {"x-api-key": f"{self.key}:{self.secret}", "Authorization": f"Bearer {self._token()}"}

    def get(self, path):
        return _send(urllib.request.Request(API + path, headers=self._headers()))

    def form(self, method, path, fields):
        data = urllib.parse.urlencode(fields, doseq=True).encode()
        req = urllib.request.Request(API + path, data=data, method=method,
                                     headers={**self._headers(), "Content-Type": "application/x-www-form-urlencoded"})
        return _send(req)

    def multipart(self, path, fields, file_field, file_path, file_name=None):
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in fields.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        name = file_name or os.path.basename(file_path)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        with open(file_path, "rb") as f:
            blob = f.read()
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{name}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n'.encode() + blob + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(API + path, data=b"".join(parts), method="POST",
                                     headers={**self._headers(), "Content-Type": f"multipart/form-data; boundary={boundary}"})
        return _send(req)

    # -------------------------------------------------------------
    def shop_id(self):
        if self.t.get("shop_id"):
            return self.t["shop_id"]
        sid = None
        try:
            sid = self.get("/users/me").get("shop_id")
        except EtsyError:
            pass
        if not sid:
            data = self.get(f"/users/{self.t['user_id']}/shops")
            sid = data.get("shop_id") or (data.get("results") or [{}])[0].get("shop_id")
        if not sid:
            raise EtsyError("This Etsy account doesn't have a shop yet.")
        self.t["shop_id"] = sid
        save_tokens(self.t)
        return sid

    def shop_name(self):
        try:
            return self.get(f"/shops/{self.shop_id()}").get("shop_name", "")
        except EtsyError:
            return ""

    def search_taxonomy(self, words):
        data = self.get("/seller-taxonomy/nodes")
        out = []

        def walk(nodes, path):
            for n in nodes:
                p = path + [n["name"]]
                if any(w.lower() in n["name"].lower() for w in words):
                    out.append((n["id"], " > ".join(p)))
                walk(n.get("children") or [], p)
        walk(data.get("results", []), [])
        return out

    def create_draft(self, book_dir, price, taxonomy_id, log=print):
        """Creates a draft digital listing with photos and the printable PDFs.
        Returns the listing id."""
        with open(os.path.join(book_dir, "listing.json"), encoding="utf-8") as f:
            lst = json.load(f)
        shop = self.shop_id()
        desc = lst.get("etsy_description") or lst.get("description") or lst.get("title")
        desc = desc.replace("<br>", "\n").replace("<br/>", "\n")
        for tag in ("<b>", "</b>", "<ul>", "</ul>", "</li>", "<p>", "</p>", "<i>", "</i>"):
            desc = desc.replace(tag, "")
        desc = desc.replace("<li>", "• ")
        log("Creating the draft listing")
        res = self.form("POST", f"/shops/{shop}/listings", {
            "quantity": 999, "title": lst.get("etsy_title") or lst["title"], "description": desc,
            "price": f"{float(price):.2f}", "who_made": "i_did", "when_made": "2020_2026",
            "taxonomy_id": int(taxonomy_id), "tags": ",".join(lst.get("etsy_tags", [])[:13]),
            "is_supply": "false", "should_auto_renew": "true", "type": "download"})
        lid = res["listing_id"]
        edir = os.path.join(book_dir, "Etsy")
        imgs = sorted(f for f in os.listdir(edir) if f.lower().endswith((".jpg", ".png")))
        front = os.path.join(book_dir, "front_cover.jpg")
        ordered = [os.path.join(edir, f) for f in imgs]
        if os.path.exists(front):
            ordered.append(front)
        for rank, p in enumerate(ordered[:10], 1):
            log(f"Uploading photo {rank}")
            self.multipart(f"/shops/{shop}/listings/{lid}/images", {"rank": rank}, "image", p)
        pdfs = sorted(f for f in os.listdir(edir) if f.lower().endswith(".pdf"))[:5]
        for rank, f in enumerate(pdfs, 1):
            log(f"Uploading download file {rank}: {f}")
            self.multipart(f"/shops/{shop}/listings/{lid}/files", {"name": f, "rank": rank}, "file",
                           os.path.join(edir, f), f)
        try:
            self.form("PATCH", f"/shops/{shop}/listings/{lid}", {"type": "download"})
        except EtsyError as e:
            log(f"Note: couldn't confirm the download type ({e})")
        return lid


def listing_url(lid):
    return f"https://www.etsy.com/your/shops/me/listing-editor/edit/{lid}"
