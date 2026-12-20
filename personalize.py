#!/usr/bin/env python3
"""Build one message per university from the database."""
import base64, hashlib, hmac, os
from datetime import date

REQUIRED = ["program", "funding_scheme", "research_area", "coordinator_name", "deadline"]

def token(email: str, secret: str) -> str:
    sig = hmac.new(secret.encode(), email.lower().encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode().rstrip("=")

def salutation(row):
    name = (row["coordinator_name"] or "").strip()
    if not name:
        return "Dear Admissions Office"
    parts = name.split()
    title = (row["coordinator_title"] or "").lower()
    if "prof" in title:
        return f"Dear Professor {parts[-1]}"
    if "dr" in title:
        return f"Dear Dr {parts[-1]}"
    return f"Dear {parts[-1]}"

def build(row, cfg):
    missing = [f for f in REQUIRED if not (row[f] or "").strip()]
    completeness = int(100 * (len(REQUIRED) - len(missing)) / len(REQUIRED))
    status = "needs_manual" if missing else "draft"

    funding_url = row["funding_url"]
    if funding_url:
        scheme_ref = f"{row['funding_scheme']} ({funding_url})"
    else:
        scheme_ref = row["funding_scheme"]

    unsub = f"{cfg['SITE_URL']}/unsubscribe?t={token(row['email'], cfg['SECRET_KEY'])}"
    subject = (f"Funding enquiry: {row['program']} ({row['degree_level']}) "
               f"— {row['deadline']} deadline")

    body = f"""{salutation(row)},

My name is {cfg['STUDENT_NAME']} and I am preparing an application to the {row['degree_level']} programme in {row['program']} at {row['name']} ({row['country']}).

I am writing because {scheme_ref} appears to cover tuition and living costs, and I want to be sure I apply through the correct route. My background is in {cfg['STUDENT_FOCUS']}, and the reason {row['name']} is on my shortlist is {row['research_area']}.

Two specific questions:

1. Is {row['funding_scheme']} considered automatically with admission, or is there a separate funding application?
2. Is there a member of the department I should contact about {row['research_area']} before the {row['deadline']} deadline?

My CV is available at {cfg['CV_URL']}.

Thank you for your time.

{cfg['STUDENT_NAME']}
{cfg['STUDENT_EMAIL']}
{cfg['STUDENT_PHONE']}

--
You are receiving this because this address is published as the programme contact for
{row['program']} at {row['name']}.
Unsubscribe: {unsub}
{cfg['POSTAL_ADDRESS']}
"""
    return subject, body, completeness, status

def config(conn):
    from os import environ
    env = {
        "STUDENT_NAME": "", "STUDENT_EMAIL": "", "STUDENT_PHONE": "",
        "STUDENT_FOCUS": "", "CV_URL": "", "SITE_URL": "",
        "POSTAL_ADDRESS": "", "SECRET_KEY": "",
    }
    stored = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")}
    for k in env:
        env[k] = environ.get(k) or stored.get(k, "")
    return env

def generate_all():
    import db
    conn = db.init()
    cfg = config(conn)
    rows = conn.execute("""
        SELECT u.*, c.id AS contact_id, c.email
        FROM universities u
        JOIN contacts c ON c.university_id = u.id
        WHERE u.is_open = 1 AND c.status = 'active'
          AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.university_id = u.id)
    """).fetchall()
    for r in rows:
        subject, body, completeness, status = build(r, cfg)
        conn.execute("""INSERT INTO messages
            (university_id, contact_id, subject, body, completeness, status)
            VALUES (?,?,?,?,?,?)""",
            (r["id"], r["contact_id"], subject, body, completeness, status))
    conn.commit()
    print(f"{len(rows)} message(s) generated")

if __name__ == "__main__":
    generate_all()