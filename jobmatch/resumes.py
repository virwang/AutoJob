"""Saved resume files: at most MAX_RESUMES per user, encrypted in the database."""
import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken

MAX_RESUMES = 10


def _box(secret):
    key = hmac.new(secret.encode(), b"resume-files-v1", hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def clean_name(filename):
    """Keep a readable file name, without folders or control characters."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"|?*').strip()
    stem = name[:-4] if name.lower().endswith(".pdf") else name
    return (stem[:100] or "resume") + ".pdf"


def listing(con, user_id):
    return con.execute("SELECT id,name,size,created FROM resumes WHERE user_id=? ORDER BY id DESC",
                       (user_id,)).fetchall()


def add(con, secret, user_id, filename, data):
    """False when the user already has MAX_RESUMES files."""
    cur = con.execute("""INSERT INTO resumes(user_id,name,size,data)
        SELECT ?,?,?,? WHERE (SELECT COUNT(*) FROM resumes WHERE user_id=?) < ?""",
                      (user_id, clean_name(filename), len(data), _box(secret).encrypt(data), user_id, MAX_RESUMES))
    return cur.rowcount == 1


def read(con, secret, user_id, resume_id):
    """(name, bytes) of one of this user's files, or None."""
    row = con.execute("SELECT name,data FROM resumes WHERE id=? AND user_id=?", (resume_id, user_id)).fetchone()
    if not row:
        return None
    try:
        return row["name"], _box(secret).decrypt(row["data"])
    except InvalidToken:  # the secret key changed since the file was saved
        return None


def delete(con, user_id, resume_id):
    return con.execute("DELETE FROM resumes WHERE id=? AND user_id=?", (resume_id, user_id)).rowcount == 1
