import re
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "astun_memory.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS facts (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def save_fact(key, value):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO facts (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (key.lower().strip(), value.strip()))
    conn.commit()
    conn.close()

def get_all_facts():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM facts")
    rows = cursor.fetchall()
    conn.close()
    return {key: value for key, value in rows}

def delete_fact(key):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM facts WHERE key = ?", (key.lower().strip(),))
    conn.commit()
    conn.close()

def facts_as_text():
    facts = get_all_facts()
    if not facts:
        return "No facts stored yet."
    return "\n".join(f"- {key}: {value}" for key, value in facts.items())

def try_parse_remember_command(text):
    match = re.fullmatch(r"(?:please\s+)?remember(?:\s+that)?\s+(.+?)\s+is\s+(.+)", text.strip(), re.IGNORECASE)
    if not match:
        return None
    key, value = (part.strip() for part in match.groups())
    if not key or not value:
        return None
    return key, value


def to_second_person(text):
    words = text.split()
    result = []
    for word in words:
        lower = word.lower()
        if lower == "my":
            result.append("your")
        elif lower == "i":
            result.append("you")
        elif lower == "i'm":
            result.append("you're")
        else:
            result.append(word)
    return " ".join(result)