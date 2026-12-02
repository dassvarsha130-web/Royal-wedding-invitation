#!/usr/bin/env python3
"""Royal wedding invitation server. Python 3.8+, standard library only."""
import os, json, sqlite3, hashlib, hmac, secrets, time, threading, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("DB_PATH", os.path.join(ROOT, "wedding.db"))
SECURE = os.environ.get("SECURE_COOKIES") == "1"
PROXY = os.environ.get("TRUST_PROXY") == "1"
CSP = ("default-src 'self'; img-src 'self' data: https:; media-src 'self' https: data:; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
       "script-src 'self' 'unsafe-inline'; frame-src https://www.google.com https://maps.google.com; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
LOCK = threading.RLock()
con = sqlite3.connect(DB, check_same_thread=False, timeout=20)
con.execute("pragma journal_mode=WAL")
con.execute("pragma foreign_keys=ON")

def q(sql, args=(), one=False):
    with LOCK:
        cur = con.execute(sql, args)
        con.commit()
        return cur.fetchone() if one else cur.fetchall()

q("create table if not exists site(k text primary key, v text)")
q("create table if not exists admin(u text primary key, salt blob, h blob)")
q("create table if not exists sess(t text primary key, csrf text, exp real)")
q("""create table if not exists rsvp(
    id text primary key, name text not null, attending text not null,
    guests integer not null, contact text, note text, created real not null
)""")

DEFAULT = {
 "a":"Chanchal","b":"Daman","mono":"C & D","date":"2027-01-25T08:00",
 "msg":"With the blessings of our families, we cordially invite you to join us on the occasion of our joyous commitment.",
 "music":"","photos":[],
 "events":[
  {"id":"wedding","name":"Wedding Ceremony","dt":"2027-01-25T08:00","venue":"","address":"Sikanderpur, near Civil Hindon Airport, Bhopura, Sahibabad","map":"","dress":""}
 ]
}

def ph(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 250000)

def S(value, limit=300):
    return value[:limit].strip() if isinstance(value, str) else ""

u, p = os.environ.get("ADMIN_USER"), os.environ.get("ADMIN_PASS")
if u and p:
    if len(p) < 12:
        raise SystemExit("ADMIN_PASS must be at least 12 characters.")
    salt = secrets.token_bytes(16)
    q("delete from admin")
    q("insert into admin values(?,?,?)", (u, salt, ph(p, salt)))
if not q("select 1 from admin"):
    raise SystemExit("First run: set ADMIN_USER and ADMIN_PASS environment variables.")

for key in ("draft", "live"):
    if not q("select 1 from site where k=?", (key,)):
        q("insert into site values(?,?)", (key, json.dumps(DEFAULT)))

def clean(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid invitation data")
    events = []
    for event in (data.get("events") or [])[:30]:
        if not isinstance(event, dict):
            continue
        events.append({k: S(event.get(k), 1000 if k == "map" else 300)
                       for k in ("id","name","dt","venue","address","map","dress")})
    photos = [x for x in (data.get("photos") or [])[:12]
              if isinstance(x, str) and x.startswith("data:image/") and len(x) < 850000]
    return {
        "a":S(data.get("a"),60), "b":S(data.get("b"),60),
        "mono":S(data.get("mono"),8), "date":S(data.get("date"),40),
        "msg":S(data.get("msg"),800), "music":S(data.get("music"),500),
        "events":events, "photos":photos
    }

failed = {}
rsvp_hits = {}
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def out(self, status, body, content_type="application/json", headers=()):
        raw = body if isinstance(body, bytes) else (
            json.dumps(body, ensure_ascii=False).encode("utf-8")
            if content_type == "application/json" else str(body).encode("utf-8"))
        self.send_response(status)
        base = [
            ("Content-Type", content_type + ("; charset=utf-8" if "charset=" not in content_type else "")),
            ("Content-Length", str(len(raw))),
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "strict-origin-when-cross-origin"),
            ("Cache-Control", "no-store"),
            ("Content-Security-Policy", CSP),
            ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
        ]
        for k, v in base + list(headers):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("Bad content length")
        if size < 1 or size > 12_000_000:
            raise ValueError("Invalid request size")
        data = json.loads(self.rfile.read(size).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid JSON")
        return data

    def ip(self):
        if PROXY:
            forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            if forwarded:
                return forwarded[:80]
        return self.client_address[0]

    def session(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        if "sid" not in cookie:
            return None
        token = cookie["sid"].value
        row = q("select csrf,exp from sess where t=?", (token,), True)
        if row and row[1] > time.time():
            return token, row[0]
        return None

    def page(self, filename):
        path = os.path.join(ROOT, filename)
        with open(path, "rb") as f:
            self.out(200, f.read(), "text/html")

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self.page("index.html")
        if path == "/admin":
            return self.page("admin.html")
        if path == "/api/site":
            row = q("select v from site where k='live'", one=True)
            return self.out(200, json.loads(row[0]))
        if path.startswith("/api/admin/"):
            sess = self.session()
            if not sess:
                return self.out(401, {"error":"Not logged in"})
            if path == "/api/admin/me":
                return self.out(200, {"csrf":sess[1]})
            if path == "/api/admin/draft":
                row = q("select v from site where k='draft'", one=True)
                return self.out(200, json.loads(row[0]))
            if path == "/api/admin/rsvps":
                rows = q("select id,name,attending,guests,contact,note,created from rsvp order by created desc")
                return self.out(200, [{"id":r[0],"name":r[1],"attending":r[2],"guests":r[3],
                    "contact":r[4],"note":r[5],"created":r[6]} for r in rows])
        return self.out(404, {"error":"Not found"})

    def guard(self):
        sess = self.session()
        if not sess:
            self.out(401, {"error":"Not logged in"})
            return None
        supplied = self.headers.get("X-CSRF", "")
        if not hmac.compare_digest(supplied, sess[1]):
            self.out(403, {"error":"Security token expired. Refresh and try again."})
            return None
        return sess

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/login":
                ip, now = self.ip(), time.time()
                failed[ip] = [t for t in failed.get(ip, []) if now-t < 900]
                if len(failed[ip]) >= 5:
                    return self.out(429, {"error":"Too many attempts. Try again in 15 minutes."})
                data = self.body()
                row = q("select u,salt,h from admin", one=True)
                valid = hmac.compare_digest(ph(str(data.get("password","")), row[1]), row[2])
                valid = valid and hmac.compare_digest(str(data.get("username","")), row[0])
                if not valid:
                    failed[ip].append(now)
                    return self.out(401, {"error":"Wrong username or password"})
                failed.pop(ip, None)
                q("delete from sess where exp<?", (now,))
                token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
                q("insert into sess values(?,?,?)", (token,csrf,now+28800))
                cookie = f"sid={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800"
                if SECURE:
                    cookie += "; Secure"
                return self.out(200, {"csrf":csrf}, headers=[("Set-Cookie",cookie)])
            if path == "/api/rsvp":
                ip, now = self.ip(), time.time()
                rsvp_hits[ip] = [t for t in rsvp_hits.get(ip,[]) if now-t < 3600]
                if len(rsvp_hits[ip]) >= 8:
                    return self.out(429, {"error":"Too many RSVP attempts. Please try again later."})
                data = self.body()
                # Honeypot field: bots often fill hidden fields; legitimate users leave it blank.
                if S(data.get("website"), 200):
                    return self.out(200, {"ok":True})
                name = S(data.get("name"), 100)
                attending = S(data.get("attending"), 10)
                guests = data.get("guests", 1)
                contact = S(data.get("contact"), 80)
                note = S(data.get("note"), 500)
                if not name or attending not in ("yes","no"):
                    return self.out(400, {"error":"Please enter your name and choose an RSVP response."})
                try:
                    guests = int(guests)
                except (ValueError, TypeError):
                    return self.out(400, {"error":"Please choose a valid guest count."})
                if guests < 1 or guests > 10 or (attending == "no" and guests != 1):
                    return self.out(400, {"error":"Guest count must be between 1 and 10."})
                rsvp_hits[ip].append(now)
                q("insert into rsvp values(?,?,?,?,?,?,?)",
                  (secrets.token_urlsafe(12),name,attending,guests,contact,note,now))
                return self.out(201, {"ok":True,"message":"Thank you! Your RSVP has been received."})
            sess = self.guard()
            if not sess:
                return
            if path == "/api/logout":
                q("delete from sess where t=?", (sess[0],))
                return self.out(200, {"ok":1})
            if path == "/api/admin/publish":
                q("update site set v=(select v from site where k='draft') where k='live'")
                return self.out(200, {"ok":1})
            if path == "/api/admin/rsvps/delete":
                data = self.body()
                rid = S(data.get("id"), 80)
                q("delete from rsvp where id=?", (rid,))
                return self.out(200, {"ok":1})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self.out(400, {"error":"Please check the submitted information."})
        return self.out(404, {"error":"Not found"})

    def do_PUT(self):
        if urlparse(self.path).path != "/api/admin/draft":
            return self.out(404, {"error":"Not found"})
        if not self.guard():
            return
        try:
            data = clean(self.body())
            q("update site set v=? where k='draft'", (json.dumps(data, ensure_ascii=False),))
            return self.out(200, {"ok":1})
        except (ValueError, TypeError):
            return self.out(400, {"error":"Invalid invitation data."})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Wedding invitation: http://localhost:{port}/  |  Admin: http://localhost:{port}/admin")
    ThreadingHTTPServer(("0.0.0.0",port),Handler).serve_forever()
