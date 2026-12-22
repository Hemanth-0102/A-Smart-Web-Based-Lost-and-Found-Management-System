
from flask import Flask, render_template, request, send_from_directory, redirect, url_for, session, abort
import sqlite3
import os
import uuid
from functools import wraps
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "findloop_secret_key_2026"

ADMIN_EMAIL = "hemanth@gmail.com"

app.config["UPLOAD_FOLDER"] = "uploads"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def get_db():
    conn = sqlite3.connect("findloop.db")
    conn.row_factory = sqlite3.Row
    return conn


def login_required(route_function):
    @wraps(route_function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return route_function(*args, **kwargs)
    return wrapper


def admin_required(route_function):
    @wraps(route_function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("user_email") != ADMIN_EMAIL.lower():
            abort(403)

        return route_function(*args, **kwargs)
    return wrapper


def create_table():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT,
            item_name TEXT,
            description TEXT,
            location TEXT,
            item_date TEXT,
            contact TEXT,
            image TEXT
        )
    """)

    item_columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(items)").fetchall()
    ]

    if "image" not in item_columns:
        conn.execute("ALTER TABLE items ADD COLUMN image TEXT")

    if "return_status" not in item_columns:
        conn.execute("""
            ALTER TABLE items
            ADD COLUMN return_status TEXT DEFAULT 'Not Returned'
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER,
            claimant_name TEXT,
            claimant_contact TEXT,
            message TEXT,
            claim_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    claim_columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(claims)").fetchall()
    ]

    if "status" not in claim_columns:
        conn.execute("""
            ALTER TABLE claims
            ADD COLUMN status TEXT DEFAULT 'Pending'
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def save_image(file):
    if not file or file.filename == "":
        return None

    filename = secure_filename(file.filename)

    if "." not in filename:
        return None

    extension = filename.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        return None

    new_name = uuid.uuid4().hex + "." + extension
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], new_name))

    return new_name


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email:
            return "Name and email are required."

        if len(password) < 6:
            return "Password must contain at least 6 characters."

        hashed_password = generate_password_hash(password)

        conn = get_db()

        existing_user = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing_user:
            conn.close()
            return "Email already registered. Please login."

        conn.execute("""
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
        """, (name, email, hashed_password))

        conn.commit()
        conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"].lower()

            return redirect(url_for("home"))

        return "Invalid email or password."

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/lost", methods=["GET", "POST"])
@login_required
def lost():
    if request.method == "POST":
        image = save_image(request.files.get("image"))

        conn = get_db()

        conn.execute("""
            INSERT INTO items
            (item_type, item_name, description, location,
             item_date, contact, image)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "Lost",
            request.form["item_name"],
            request.form["description"],
            request.form["location"],
            request.form["item_date"],
            request.form["contact"],
            image
        ))

        conn.commit()
        conn.close()

        return "Lost Item Report Submitted Successfully!"

    return render_template("lost.html")


@app.route("/found", methods=["GET", "POST"])
@login_required
def found():
    if request.method == "POST":
        image = save_image(request.files.get("image"))

        conn = get_db()

        conn.execute("""
            INSERT INTO items
            (item_type, item_name, description, location,
             item_date, contact, image)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "Found",
            request.form["item_name"],
            request.form["description"],
            request.form["location"],
            request.form["item_date"],
            request.form["contact"],
            image
        ))

        conn.commit()
        conn.close()

        return "Found Item Report Submitted Successfully!"

    return render_template("found.html")


@app.route("/items")
def items():
    search = request.args.get("search", "").strip()

    conn = get_db()

    results = conn.execute("""
        SELECT * FROM items
        WHERE item_name LIKE ?
           OR location LIKE ?
           OR description LIKE ?
        ORDER BY id DESC
    """, (
        "%" + search + "%",
        "%" + search + "%",
        "%" + search + "%"
    )).fetchall()

    conn.close()

    return render_template(
        "items.html",
        items=results,
        search=search
    )


@app.route("/claim/<int:item_id>", methods=["GET", "POST"])
@login_required
def claim(item_id):
    conn = get_db()

    item = conn.execute(
        "SELECT * FROM items WHERE id = ? AND item_type = 'Found'",
        (item_id,)
    ).fetchone()

    if item is None:
        conn.close()
        return "Found item not available."

    if request.method == "POST":
        conn.execute("""
            INSERT INTO claims
            (item_id, claimant_name, claimant_contact, message)
            VALUES (?, ?, ?, ?)
        """, (
            item_id,
            request.form["claimant_name"],
            request.form["claimant_contact"],
            request.form["message"]
        ))

        conn.commit()
        conn.close()

        return "Claim Request Submitted Successfully!"

    conn.close()

    return render_template("claim.html", item=item)


@app.route("/update_claim/<int:claim_id>/<status>", methods=["POST"])
@admin_required
def update_claim(claim_id, status):
    if status not in ["Approved", "Rejected"]:
        return "Invalid claim status."

    conn = get_db()

    conn.execute(
        "UPDATE claims SET status = ? WHERE id = ?",
        (status, claim_id)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("admin"))


@app.route("/update_return/<int:item_id>", methods=["POST"])
@admin_required
def update_return(item_id):
    status = request.form.get("return_status")

    if status not in ["Returned", "Not Returned"]:
        return "Invalid return status."

    conn = get_db()

    conn.execute("""
        UPDATE items SET return_status = ?
        WHERE id = ? AND item_type = 'Found'
    """, (status, item_id))

    conn.commit()
    conn.close()

    return redirect(url_for("admin"))


@app.route("/admin")
@admin_required
def admin():
    conn = get_db()

    items = conn.execute(
        "SELECT * FROM items ORDER BY id DESC"
    ).fetchall()

    claims = conn.execute("""
        SELECT claims.*, items.item_name
        FROM claims
        LEFT JOIN items ON claims.item_id = items.id
        ORDER BY claims.id DESC
    """).fetchall()

    total = len(items)

    lost_count = conn.execute(
        "SELECT COUNT(*) FROM items WHERE item_type = 'Lost'"
    ).fetchone()[0]

    found_count = conn.execute(
        "SELECT COUNT(*) FROM items WHERE item_type = 'Found'"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "admin.html",
        items=items,
        claims=claims,
        total=total,
        lost_count=lost_count,
        found_count=found_count
    )


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(
        app.config["UPLOAD_FOLDER"], filename
    )


if __name__ == "__main__":
    create_table()
    app.run(debug=True)
