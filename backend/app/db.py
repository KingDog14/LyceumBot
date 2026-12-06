# Copyright (c) 2026 Король Дмитрий. All rights reserved.

import sqlite3
import json
import os
import secrets
from typing import Optional, List, Dict

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(12))

def format_code(code: str) -> str:
    return f"{code[:4]}-{code[4:8]}-{code[8:12]}"

class DB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init()
        self._migrate()

    def _init(self):
        c = self.conn.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            access_code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            role TEXT DEFAULT 'student',
            is_banned INTEGER DEFAULT 0,
            history TEXT DEFAULT '[]',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            embedding TEXT,
            meta TEXT,
            owner_id INTEGER,
            file_path TEXT,
            mime_type TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS config(
            key TEXT PRIMARY KEY,
            value TEXT
        )""")
        self.conn.commit()

    def _migrate(self):
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(users)").fetchall()}
        if "is_banned" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
        if "history" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN history TEXT DEFAULT '[]'")
        
        doc_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(docs)").fetchall()}
        if "owner_id" not in doc_cols:
            self.conn.execute("ALTER TABLE docs ADD COLUMN owner_id INTEGER")
        if "file_path" not in doc_cols:
            self.conn.execute("ALTER TABLE docs ADD COLUMN file_path TEXT")
        if "mime_type" not in doc_cols:
            self.conn.execute("ALTER TABLE docs ADD COLUMN mime_type TEXT")
        self.conn.commit()

    # ---------- Config ----------
    def get_config(self, key: str, default: str = "") -> str:
        cur = self.conn.execute("SELECT value FROM config WHERE key=?", (key,))
        r = cur.fetchone()
        return r[0] if r else default

    def set_config(self, key: str, value: str):
        self.conn.execute(
            "INSERT INTO config(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value)
        )
        self.conn.commit()

    # ---------- Users ----------
    def create_user(self, access_code: str, name: str, role: str = "student") -> int:
        c = self.conn.cursor()
        c.execute("INSERT INTO users(access_code, name, role) VALUES(?,?,?)", (access_code, name, role))
        self.conn.commit()
        return c.lastrowid

    def get_user_by_id(self, uid: int) -> Optional[Dict]:
        cur = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,))
        r = cur.fetchone()
        return dict(r) if r else None

    def get_user_by_code(self, code: str) -> Optional[Dict]:
        cur = self.conn.execute("SELECT * FROM users WHERE access_code=?", (code,))
        r = cur.fetchone()
        return dict(r) if r else None

    def set_role(self, uid: int, role: str):
        self.conn.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
        self.conn.commit()

    def set_ban(self, uid: int, is_banned: bool):
        self.conn.execute("UPDATE users SET is_banned=? WHERE id=?", (1 if is_banned else 0, uid))
        self.conn.commit()

    def generate_unique_code(self, reserved: set) -> str:
        for _ in range(200):
            code = generate_code()
            if code in reserved: continue
            if self.get_user_by_code(code): continue
            return code
        raise RuntimeError("Не удалось сгенерировать уникальный код")

    def list_users(self) -> List[Dict]:
        cur = self.conn.execute("SELECT id, access_code, name, role, is_banned, created_at FROM users ORDER BY id")
        return [dict(r) for r in cur.fetchall()]

    # ---------- History (Для одного чата) ----------
    def get_user_history(self, uid: int) -> List[Dict]:
        u = self.get_user_by_id(uid)
        if not u or not u.get("history"): return []
        try: 
            return json.loads(u["history"])
        except Exception: 
            return []

    def set_user_history(self, uid: int, history: List[Dict]):
        self.conn.execute(
            "UPDATE users SET history=? WHERE id=?", 
            (json.dumps(history, ensure_ascii=False), uid)
        )
        self.conn.commit()

    # ---------- Docs ----------
    def add_doc(self, title, content, embedding=None, meta=None, owner_id=None, file_path=None, mime_type=None) -> int:
        c = self.conn.cursor()
        c.execute("INSERT INTO docs(title, content, embedding, meta, owner_id, file_path, mime_type) VALUES(?,?,?,?,?,?,?)",
                  (title, content, json.dumps(embedding) if embedding else None, json.dumps(meta or {}, ensure_ascii=False), owner_id, file_path, mime_type))
        self.conn.commit()
        return c.lastrowid

    def list_docs(self) -> List[Dict]:
        cur = self.conn.execute("SELECT * FROM docs")
        out = []
        for r in cur.fetchall():
            d = dict(r)
            d["embedding"] = json.loads(d["embedding"]) if d["embedding"] else None
            d["meta"] = json.loads(d["meta"]) if d["meta"] else {}
            out.append(d)
        return out

    def list_docs_for_ui(self, user: Dict) -> List[Dict]:
        all_docs = self.list_docs()
        if user["role"] == "admin": return all_docs
        return [d for d in all_docs if d.get("owner_id") == user["id"]]

    def list_docs_for_rag(self, user: Dict) -> List[Dict]:
        all_docs = self.list_docs()
        return [d for d in all_docs if d.get("owner_id") is None or d.get("owner_id") == user["id"]]

    def get_doc(self, doc_id: int) -> Optional[Dict]:
        cur = self.conn.execute("SELECT * FROM docs WHERE id=?", (doc_id,))
        r = cur.fetchone()
        return dict(r) if r else None

    def delete_doc(self, doc_id: int):
        self.conn.execute("DELETE FROM docs WHERE id=?", (doc_id,))
        self.conn.commit()
