import os
from datetime import date
from flask import Flask, request, abort
from markupsafe import escape

import db, personalize

app = Flask(__name__)

PAGE = """<!doctype html><meta charset=utf-8><title>Outreach queue</title>
<style>body{font:15px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}
.m{border:1px solid #ccc;padding:1rem;margin:1rem 0;border-radius:6px}
.flag{color:#b00;font-weight:600}.ok{color:#070}pre{white-space:pre-wrap;background:#f7f7f7;padding:.75rem}</style>
<h1>Message queue</h1><p><b>%(today)s</b> — today's warm-up cap: <b>%(cap)s</b>, sent so far: <b>%(used)s</b></p>%(body)s"""

def render():
    conn = db.connect()
    cap = __import__("sender").daily_cap(conn)
    used = conn.execute("SELECT COUNT(*) FROM sends WHERE day=?", (date.today().isoformat(),)).fetchone()[0]
    chunks = []
    for m in conn.execute("""
        SELECT m.id, m.subject, m.body, m.status, m.completeness,
               u.name AS uni, u.country, c.email
        FROM messages m
        JOIN universities u ON u.id = m.university_id
        JOIN contacts c ON c.id = m.contact_id
        ORDER BY CASE m.status WHEN 'needs_manual' THEN 0 WHEN 'draft' THEN 1 ELSE 2 END, u.country
        LIMIT 200
    """):
        cls = "flag" if m["status"] == "needs_manual" else "ok"
        btns = ""
        if m["status"] in ("draft",):
            btns = (f'<form method=post action="/approve/{m["id"]}" style="display:inline">'
                    f'<button>Approve</button></form> '
                    f'<form method=post action="/reject/{m["id"]}" style="display:inline">'
                    f'<button>Reject</button></form>')
        chunks.append(
            f'<div class=m><b>{escape(m["uni"])}</b> — {escape(m["country"])} → {escape(m["email"])}'
            f' <span class={cls}>[{escape(m["status"])} {m["completeness"]}%]</span>'
            f'<div><b>Subject:</b> {escape(m["subject"] or "")}</div>'
            f'<pre>{escape(m["body"] or "")}</pre>{btns}</div>')
    return PAGE % {"today": date.today().isoformat(), "cap": cap, "used": used, "body": "".join(chunks)}

@app.get("/")
def queue():
    return render()

@app.post("/approve/<int:mid>")
def approve(mid):
    conn = db.connect()
    conn.execute("UPDATE messages SET status='approved', approved_at=datetime('now') WHERE id=? AND status='draft'", (mid,))
    conn.commit()
    return render()

@app.post("/reject/<int:mid>")
def reject(mid):
    conn = db.connect()
    conn.execute("UPDATE messages SET status='rejected' WHERE id=?", (mid,))
    conn.commit()
    return render()

@app.get("/unsubscribe")
def unsubscribe():
    t = request.args.get("t", "")
    conn = db.connect()
    row = conn.execute("""
        SELECT c.email FROM contacts c
        WHERE c.email NOT IN (SELECT email FROM suppressions)
    """).fetchall()
    key = personalize.config(conn)["SECRET_KEY"]
    match = next((r["email"] for r in row
                  if personalize.token(r["email"], key) == t), None)
    if not match:
        abort(404)
    conn.execute("INSERT OR IGNORE INTO suppressions (email, reason) VALUES (?, 'unsubscribe')", (match,))
    conn.execute("UPDATE contacts SET status='unsubscribed' WHERE email=?", (match,))
    conn.commit()
    return "You have been unsubscribed and will not receive further mail."

@app.post("/webhook/bounce")
def bounce():
    if request.headers.get("X-Webhook-Secret") != os.environ.get("WEBHOOK_SECRET"):
        abort(403)
    email = (request.json or {}).get("email")
    reason = (request.json or {}).get("reason", "bounce")
    if not email:
        abort(400)
    conn = db.connect()
    conn.execute("INSERT OR IGNORE INTO suppressions (email, reason) VALUES (?, ?)", (email, reason))
    conn.execute("UPDATE contacts SET status='bounced' WHERE email=?", (email,))
    conn.commit()
    return "", 204

if __name__ == "__main__":
    app.run(port=5000)