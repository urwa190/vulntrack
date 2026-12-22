"""VulnTrack API - Security Incident & Vulnerability Tracker (Flask + PostgreSQL).

Modules: auth, incidents, assets, team, activity log, stats, reports (CSV).
"""
import csv
import io
import os
import time
from functools import wraps

import psycopg2
import psycopg2.extras
from flask import Flask, Response, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

app = Flask(__name__)
app.json.sort_keys = False  # keep Low -> Critical order in JSON responses

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "admin123")
TOKEN_MAX_AGE = 60 * 60 * 8  # 8 hours

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "db"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "vulntrack"),
    "user": os.getenv("DB_USER", "vulnuser"),
    "password": os.getenv("DB_PASSWORD", "vulnpass"),
}

SEVERITIES = ["Low", "Medium", "High", "Critical"]
STATUSES = ["Open", "In Progress", "Resolved"]
ASSET_TYPES = ["Server", "Web App", "Database", "Network", "Endpoint", "Cloud"]
ROLES = ["Security Analyst", "DevOps Engineer", "Developer", "Manager"]

serializer = URLSafeTimedSerializer(SECRET_KEY)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS team_members (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL,
    role VARCHAR(40) NOT NULL DEFAULT 'Security Analyst',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS assets (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    type VARCHAR(30) NOT NULL DEFAULT 'Server',
    criticality VARCHAR(10) NOT NULL DEFAULT 'Medium',
    owner VARCHAR(100) DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    description TEXT DEFAULT '',
    severity VARCHAR(10) NOT NULL DEFAULT 'Medium',
    status VARCHAR(15) NOT NULL DEFAULT 'Open',
    asset VARCHAR(100) DEFAULT '',
    assignee_id INTEGER REFERENCES team_members(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS
    assignee_id INTEGER REFERENCES team_members(id) ON DELETE SET NULL;
CREATE TABLE IF NOT EXISTS activity_log (
    id SERIAL PRIMARY KEY,
    action VARCHAR(30) NOT NULL,
    entity VARCHAR(30) NOT NULL,
    detail VARCHAR(250) DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
"""

INCIDENT_SELECT = (
    "SELECT i.*, t.name AS assignee_name FROM incidents i "
    "LEFT JOIN team_members t ON t.id = i.assignee_id"
)


# ------------------------------------------------------------- database
def get_conn(retries=30, delay=2):
    """Connect to Postgres, retrying while the DB container is starting."""
    last_err = None
    for _ in range(retries):
        try:
            return psycopg2.connect(**DB_CONFIG)
        except psycopg2.OperationalError as err:
            last_err = err
            time.sleep(delay)
    raise last_err


def query(sql, params=None, fetch="all"):
    conn = get_conn(retries=5, delay=1)
    try:
        with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params or ())
            if fetch == "all":
                return cur.fetchall()
            if fetch == "one":
                return cur.fetchone()
            return None
    finally:
        conn.close()


def init_db():
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
    finally:
        conn.close()


def serialize(row):
    row = dict(row)
    if row.get("created_at"):
        row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M")
    return row


def log(action, entity, detail=""):
    """Write one line to the audit trail."""
    query(
        "INSERT INTO activity_log (action, entity, detail) VALUES (%s, %s, %s)",
        (action, entity, str(detail)[:250]),
        fetch=None,
    )


# ----------------------------------------------------------------- auth
def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header.replace("Bearer ", "", 1).strip()
        if not token:
            return jsonify(error="Missing token"), 401
        try:
            serializer.loads(token, max_age=TOKEN_MAX_AGE)
        except SignatureExpired:
            return jsonify(error="Token expired"), 401
        except BadSignature:
            return jsonify(error="Invalid token"), 401
        return fn(*args, **kwargs)

    return wrapper


def text(data, key, maxlen):
    return str(data.get(key) or "").strip()[:maxlen]


def build_update(table, allowed, data, row_id):
    fields = [f for f in allowed if f in data]
    if not fields:
        return False  # nothing to update (None means row not found)
    sets = ", ".join("%s = %%s" % f for f in fields)
    return query(
        "UPDATE %s SET %s WHERE id = %%s RETURNING *" % (table, sets),
        [data[f] for f in fields] + [row_id],
        fetch="one",
    )


# ---------------------------------------------------------- health/login
@app.get("/api/health")
def health():
    try:
        query("SELECT 1", fetch="one")
        return jsonify(status="ok", database="connected")
    except Exception as err:  # noqa: BLE001
        return jsonify(status="degraded", database="unreachable", detail=str(err)), 503


@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    if data.get("username") == ADMIN_USER and data.get("password") == ADMIN_PASS:
        log("login", "auth", "User %s signed in" % ADMIN_USER)
        return jsonify(token=serializer.dumps({"user": ADMIN_USER}), user=ADMIN_USER)
    return jsonify(error="Invalid username or password"), 401


# ------------------------------------------------------------ incidents
def validate_incident(data, partial=False):
    errors = []
    if not partial or "title" in data:
        title = text(data, "title", 1000)
        if not title:
            errors.append("title is required")
        elif len(title) > 150:
            errors.append("title too long (max 150)")
    if "severity" in data and data["severity"] not in SEVERITIES:
        errors.append("severity must be one of %s" % SEVERITIES)
    if "status" in data and data["status"] not in STATUSES:
        errors.append("status must be one of %s" % STATUSES)
    if data.get("assignee_id") not in (None, ""):
        try:
            aid = int(data["assignee_id"])
            if not query("SELECT 1 FROM team_members WHERE id = %s", (aid,), fetch="one"):
                errors.append("assignee not found")
        except (TypeError, ValueError):
            errors.append("assignee_id must be a number")
    return errors


def get_incident(incident_id):
    return query(INCIDENT_SELECT + " WHERE i.id = %s", (incident_id,), fetch="one")


@app.get("/api/incidents")
@require_auth
def list_incidents():
    clauses, params = [], []
    severity, status, q = request.args.get("severity"), request.args.get("status"), request.args.get("q", "").strip()
    if severity in SEVERITIES:
        clauses.append("i.severity = %s")
        params.append(severity)
    if status in STATUSES:
        clauses.append("i.status = %s")
        params.append(status)
    if q:
        clauses.append("(i.title ILIKE %s OR i.asset ILIKE %s OR i.description ILIKE %s)")
        params += ["%" + q + "%"] * 3
    sql = INCIDENT_SELECT + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY i.id DESC"
    return jsonify([serialize(r) for r in query(sql, params)])


@app.post("/api/incidents")
@require_auth
def create_incident():
    data = request.get_json(silent=True) or {}
    errors = validate_incident(data)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    new = query(
        "INSERT INTO incidents (title, description, severity, status, asset, assignee_id) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (
            text(data, "title", 150),
            text(data, "description", 1000),
            data.get("severity", "Medium"),
            data.get("status", "Open"),
            text(data, "asset", 100),
            data.get("assignee_id") or None,
        ),
        fetch="one",
    )
    log("created", "incident", "#%s %s" % (new["id"], text(data, "title", 80)))
    return jsonify(serialize(get_incident(new["id"]))), 201


@app.put("/api/incidents/<int:incident_id>")
@require_auth
def update_incident(incident_id):
    data = request.get_json(silent=True) or {}
    errors = validate_incident(data, partial=True)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    if "assignee_id" in data and data["assignee_id"] == "":
        data["assignee_id"] = None
    row = build_update("incidents", ("title", "description", "severity", "status", "asset", "assignee_id"), data, incident_id)
    if row is False:
        return jsonify(error="nothing to update"), 400
    if row is None:
        return jsonify(error="not found"), 404
    log("updated", "incident", "#%s %s" % (incident_id, ", ".join("%s=%s" % (k, v) for k, v in data.items() if k != "title")[:120]))
    return jsonify(serialize(get_incident(incident_id)))


@app.delete("/api/incidents/<int:incident_id>")
@require_auth
def delete_incident(incident_id):
    row = query("DELETE FROM incidents WHERE id = %s RETURNING id, title", (incident_id,), fetch="one")
    if not row:
        return jsonify(error="not found"), 404
    log("deleted", "incident", "#%s %s" % (row["id"], row["title"][:80]))
    return jsonify(deleted=incident_id)


# --------------------------------------------------------------- assets
def validate_asset(data, partial=False):
    errors = []
    if not partial or "name" in data:
        if not text(data, "name", 1000):
            errors.append("name is required")
        elif len(text(data, "name", 1000)) > 100:
            errors.append("name too long (max 100)")
    if "type" in data and data["type"] not in ASSET_TYPES:
        errors.append("type must be one of %s" % ASSET_TYPES)
    if "criticality" in data and data["criticality"] not in SEVERITIES:
        errors.append("criticality must be one of %s" % SEVERITIES)
    return errors


@app.get("/api/assets")
@require_auth
def list_assets():
    rows = query(
        "SELECT a.*, (SELECT COUNT(*) FROM incidents i WHERE i.asset = a.name AND i.status <> 'Resolved') "
        "AS open_incidents FROM assets a ORDER BY a.id DESC"
    )
    return jsonify([serialize(r) for r in rows])


@app.post("/api/assets")
@require_auth
def create_asset():
    data = request.get_json(silent=True) or {}
    errors = validate_asset(data)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    name = text(data, "name", 100)
    if query("SELECT 1 FROM assets WHERE name = %s", (name,), fetch="one"):
        return jsonify(error="asset name already exists"), 409
    row = query(
        "INSERT INTO assets (name, type, criticality, owner) VALUES (%s, %s, %s, %s) RETURNING *",
        (name, data.get("type", "Server"), data.get("criticality", "Medium"), text(data, "owner", 100)),
        fetch="one",
    )
    log("created", "asset", name)
    row = dict(row, open_incidents=0)
    return jsonify(serialize(row)), 201


@app.put("/api/assets/<int:asset_id>")
@require_auth
def update_asset(asset_id):
    data = request.get_json(silent=True) or {}
    errors = validate_asset(data, partial=True)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    old = query("SELECT name FROM assets WHERE id = %s", (asset_id,), fetch="one")
    if not old:
        return jsonify(error="not found"), 404
    if "name" in data:
        data["name"] = text(data, "name", 100)
    row = build_update("assets", ("name", "type", "criticality", "owner"), data, asset_id)
    if row is False:
        return jsonify(error="nothing to update"), 400
    if "name" in data and data["name"] != old["name"]:
        query("UPDATE incidents SET asset = %s WHERE asset = %s", (data["name"], old["name"]), fetch=None)
    log("updated", "asset", row["name"])
    return jsonify(serialize(row))


@app.delete("/api/assets/<int:asset_id>")
@require_auth
def delete_asset(asset_id):
    row = query("DELETE FROM assets WHERE id = %s RETURNING id, name", (asset_id,), fetch="one")
    if not row:
        return jsonify(error="not found"), 404
    log("deleted", "asset", row["name"])
    return jsonify(deleted=asset_id)


# ----------------------------------------------------------------- team
def validate_member(data, partial=False):
    errors = []
    if not partial or "name" in data:
        if not text(data, "name", 1000):
            errors.append("name is required")
    if not partial or "email" in data:
        email = text(data, "email", 1000)
        if "@" not in email or "." not in email.split("@")[-1]:
            errors.append("a valid email is required")
    if "role" in data and data["role"] not in ROLES:
        errors.append("role must be one of %s" % ROLES)
    return errors


@app.get("/api/team")
@require_auth
def list_team():
    rows = query(
        "SELECT t.*, (SELECT COUNT(*) FROM incidents i WHERE i.assignee_id = t.id AND i.status <> 'Resolved') "
        "AS open_incidents FROM team_members t ORDER BY t.id"
    )
    return jsonify([serialize(r) for r in rows])


@app.post("/api/team")
@require_auth
def create_member():
    data = request.get_json(silent=True) or {}
    errors = validate_member(data)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    row = query(
        "INSERT INTO team_members (name, email, role) VALUES (%s, %s, %s) RETURNING *",
        (text(data, "name", 100), text(data, "email", 120), data.get("role", "Security Analyst")),
        fetch="one",
    )
    log("created", "team", row["name"])
    return jsonify(serialize(dict(row, open_incidents=0))), 201


@app.put("/api/team/<int:member_id>")
@require_auth
def update_member(member_id):
    data = request.get_json(silent=True) or {}
    errors = validate_member(data, partial=True)
    if errors:
        return jsonify(error="; ".join(errors)), 400
    row = build_update("team_members", ("name", "email", "role"), data, member_id)
    if row is False:
        return jsonify(error="nothing to update"), 400
    if row is None:
        return jsonify(error="not found"), 404
    log("updated", "team", row["name"])
    return jsonify(serialize(row))


@app.delete("/api/team/<int:member_id>")
@require_auth
def delete_member(member_id):
    row = query("DELETE FROM team_members WHERE id = %s RETURNING id, name", (member_id,), fetch="one")
    if not row:
        return jsonify(error="not found"), 404
    log("deleted", "team", row["name"])
    return jsonify(deleted=member_id)


# ------------------------------------------------- activity, stats, reports
@app.get("/api/activity")
@require_auth
def activity():
    try:
        limit = max(1, min(int(request.args.get("limit", 50)), 200))
    except ValueError:
        limit = 50
    rows = query("SELECT * FROM activity_log ORDER BY id DESC LIMIT %s", (limit,))
    return jsonify([serialize(r) for r in rows])


@app.get("/api/stats")
@require_auth
def stats():
    total = query("SELECT COUNT(*) AS n FROM incidents", fetch="one")["n"]
    by_sev = {s: 0 for s in SEVERITIES}
    by_status = {s: 0 for s in STATUSES}
    for r in query("SELECT severity, COUNT(*) AS n FROM incidents GROUP BY severity"):
        by_sev[r["severity"]] = r["n"]
    for r in query("SELECT status, COUNT(*) AS n FROM incidents GROUP BY status"):
        by_status[r["status"]] = r["n"]
    open_critical = query(
        "SELECT COUNT(*) AS n FROM incidents WHERE severity = 'Critical' AND status <> 'Resolved'", fetch="one"
    )["n"]
    return jsonify(
        total=total,
        by_severity=by_sev,
        by_status=by_status,
        assets=query("SELECT COUNT(*) AS n FROM assets", fetch="one")["n"],
        team=query("SELECT COUNT(*) AS n FROM team_members", fetch="one")["n"],
        open_critical=open_critical,
        resolution_rate=round(100 * by_status["Resolved"] / total) if total else 0,
    )


@app.get("/api/reports/incidents.csv")
@require_auth
def export_csv():
    rows = query(INCIDENT_SELECT + " ORDER BY i.id")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "title", "asset", "severity", "status", "assignee", "created_at", "description"])
    for r in rows:
        r = serialize(r)
        writer.writerow([r["id"], r["title"], r["asset"], r["severity"], r["status"],
                         r.get("assignee_name") or "", r["created_at"], r["description"]])
    log("exported", "report", "Incidents CSV (%d rows)" % len(rows))
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=vulntrack-incidents.csv"},
    )


# Create tables on startup (works under gunicorn and `python app.py`).
init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
