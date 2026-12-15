from werkzeug.security import generate_password_hash

# Demo accounts for local use only. Change or remove them before any real use.
DEMO_USERS = (
    ("doctor", "Dr. Anita Rao", "doctor", "doctor123"),
    ("pharmacist", "Kiran Mehta", "pharmacist", "pharmacist123"),
)


def create_user(db, username, full_name, role, password):
    username = username.strip()
    if not username or not full_name.strip():
        raise ValueError("Username and full name are required.")
    if role not in ("doctor", "pharmacist"):
        raise ValueError("Role must be doctor or pharmacist.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    exists = db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
    if exists:
        raise ValueError(f"A user named '{username}' already exists.")
    cursor = db.execute(
        "INSERT INTO users (username, full_name, role, password_hash) VALUES (?, ?, ?, ?)",
        (username, full_name.strip(), role, generate_password_hash(password)),
    )
    db.commit()
    return cursor.lastrowid


def ensure_demo_users(db):
    """Create the demo accounts if missing. Returns {role: user_id}."""
    ids = {}
    for username, full_name, role, password in DEMO_USERS:
        row = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        ids[role] = row["id"] if row else create_user(db, username, full_name, role, password)
    return ids
