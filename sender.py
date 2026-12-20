#!/usr/bin/env python3
"""Rate-limited, warm-up-aware sender."""
import os, random, smtplib, time
from datetime import date
from email.message import EmailMessage
from email.utils import make_msgid, formatdate

import db, personalize

# emails per day, indexed by week since first send
WARMUP = [20, 40, 80, 150, 250, 400]

def daily_cap(conn):
    first = conn.execute("SELECT MIN(day) FROM sends").fetchone()[0]
    if not first:
        return WARMUP[0]
    week = (date.today() - date.fromisoformat(first)).days // 7
    return WARMUP[min(week, len(WARMUP) - 1)]

def smtp_send(cfg, msg, to_addr):
    host = os.environ["SMTP_HOST"]          # e.g. email-smtp.eu-central-1.amazonaws.com
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(msg, from_addr=cfg["FROM_ADDRESS"], to_addrs=[to_addr])

def send_batch(dry_run=True, max_send=50):
    conn = db.init()
    cfg = personalize.config(conn)
    cap = daily_cap(conn)
    today = date.today().isoformat()
    used = conn.execute("SELECT COUNT(*) FROM sends WHERE day=?", (today,)).fetchone()[0]
    budget = max(0, min(cap - used, max_send))

    if budget == 0:
        print(f"daily cap reached ({used}/{cap}). nothing sent.")
        return

    rows = conn.execute("""
        SELECT m.id, m.subject, m.body, c.email, u.name AS uni
        FROM messages m
        JOIN contacts c ON c.id = m.contact_id
        JOIN universities u ON u.id = m.university_id
        WHERE m.status = 'approved'
          AND c.status = 'active'
          AND c.email NOT IN (SELECT email FROM suppressions)
        ORDER BY m.id
        LIMIT ?
    """, (budget,)).fetchall()

    for r in rows:
        unsub = f"{cfg['SITE_URL']}/unsubscribe?t={personalize.token(r['email'], cfg['SECRET_KEY'])}"
        msg = EmailMessage()
        msg["Subject"] = r["subject"]
        msg["From"] = f"{cfg['STUDENT_NAME']} <{cfg['FROM_ADDRESS']}>"
        msg["To"] = r["email"]
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=cfg["FROM_ADDRESS"].split("@")[1])
        msg["Reply-To"] = cfg["STUDENT_EMAIL"]
        msg["List-Unsubscribe"] = f"<{unsub}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        msg.set_content(r["body"])

        if dry_run:
            print("-" * 60)
            print("To:", r["email"], "|", r["uni"])
            print("Subject:", r["subject"])
            print(r["body"])
            continue

        try:
            smtp_send(cfg, msg, r["email"])
        except smtplib.SMTPRecipientsRefused:
            conn.execute("INSERT OR IGNORE INTO suppressions (email, reason) VALUES (?, 'bounce')", (r["email"],))
            conn.execute("UPDATE contacts SET status='bounced' WHERE email=?", (r["email"],))
            conn.execute("UPDATE messages SET status='failed' WHERE id=?", (r["id"],))
            conn.commit()
            continue
        except Exception as e:
            print("error sending to", r["email"], e)
            continue

        conn.execute("UPDATE messages SET status='sent', sent_at=datetime('now') WHERE id=?", (r["id"],))
        conn.execute("INSERT INTO sends (message_id, day) VALUES (?, ?)", (r["id"], today))
        conn.commit()
        print("sent:", r["uni"])
        time.sleep(random.uniform(20, 90))   # human-ish spacing

if __name__ == "__main__":
    send_batch(dry_run="--send" not in os.sys.argv)