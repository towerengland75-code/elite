import sqlite3
from pathlib import Path

DB = Path(__file__).with_name("outreach.db")

def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init():
    conn = connect()
    conn.executescript(Path(__file__).with_name("schema.sql").read_text())
    conn.commit()
    return conn