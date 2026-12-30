import os, re, sqlite3, secrets
from datetime import datetime, date
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "lost_link.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

CATEGORIES = ["Electronics", "Books & Notes", "ID Cards", "Keys", "Bags", "Clothing", "Accessories", "Other"]
ROLES = ["Student", "Faculty", "Staff"]

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('Student','Faculty','Staff','Admin')),
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS items (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
      item_type TEXT NOT NULL CHECK(item_type IN ('lost','found')),
      name TEXT NOT NULL, category TEXT NOT NULL, colour TEXT NOT NULL,
      description TEXT NOT NULL, item_date TEXT NOT NULL, location TEXT NOT NULL,
      image TEXT, contact TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS claims (
      id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL REFERENCES items(id),
      claimant_id INTEGER NOT NULL REFERENCES users(id), message TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(item_id, claimant_id)
    );
    CREATE TABLE IF NOT EXISTS notifications (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
      message TEXT NOT NULL, link TEXT, is_read INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS complaints (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
      category TEXT NOT NULL, description TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Open', admin_note TEXT,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)
    admin_email = os.environ.get("LOST_LINK_ADMIN_EMAIL", "admin@lostlink.local").lower()
    admin_password = os.environ.get("LOST_LINK_ADMIN_PASSWORD", "Admin@12345")
    exists = db.execute("SELECT id FROM users WHERE email=?", (admin_email,)).fetchone()
    if not exists:
        db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                   ("LOST LINK Administrator", admin_email, generate_password_hash(admin_password), "Admin"))
    db.commit()
    db.close()

@app.before_request
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(24)
    if request.method == "POST":
        supplied = request.form.get("csrf_token", "")
        if not supplied or not secrets.compare_digest(supplied, session.get("csrf_token", "")):
            abort(400, description="Your form session expired. Please go back and try again.")

@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "csrf_token": session.get("csrf_token"),
            "categories": CATEGORIES, "today": date.today().isoformat()}

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT id,name,email,role FROM users WHERE id=?", (uid,)).fetchone()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        if user["role"] != "Admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

def notify(user_id, message, link=None):
    get_db().execute("INSERT INTO notifications(user_id,message,link) VALUES(?,?,?)",
                     (user_id, message, link))
    get_db().commit()

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def save_image(file):
    if not file or not file.filename:
        return None
    if not allowed_file(file.filename):
        raise ValueError("Image must be PNG, JPG, JPEG, WEBP or GIF.")
    ext = file.filename.rsplit(".", 1)[1].lower()
    filename = secure_filename(f"{secrets.token_hex(12)}.{ext}")
    file.save(UPLOAD_DIR / filename)
    return filename

def valid_date(value):
    try:
        return date.fromisoformat(value) <= date.today()
    except ValueError:
        return False

def item_matches(item, other):
    score = 0
    if item["category"].lower() == other["category"].lower(): score += 30
    if item["colour"].lower() == other["colour"].lower(): score += 20
    if item["location"].lower() == other["location"].lower(): score += 20
    a, b = set(re.findall(r"[a-z0-9]+", item["name"].lower() + " " + item["description"].lower())), set(re.findall(r"[a-z0-9]+", other["name"].lower() + " " + other["description"].lower()))
    meaningful = (a & b) - {"the","and","with","for","from","this","that","item","lost","found","has","was","have","its","near"}
    meaningful = {w for w in meaningful if len(w) > 2}
    score += min(30, len(meaningful) * 10)
    try:
        days = abs((date.fromisoformat(item["item_date"]) - date.fromisoformat(other["item_date"])).days)
        if days <= 3: score += 10
        elif days <= 7: score += 5
    except Exception:
        pass
    return min(score, 100)

@app.route("/")
def home():
    db = get_db()
    stats = {
        "lost": db.execute("SELECT COUNT(*) FROM items WHERE item_type='lost' AND status='active'").fetchone()[0],
        "found": db.execute("SELECT COUNT(*) FROM items WHERE item_type='found' AND status='active'").fetchone()[0],
        "returned": db.execute("SELECT COUNT(*) FROM items WHERE status='returned'").fetchone()[0],
    }
    recent = db.execute("SELECT items.*,users.name AS reporter FROM items JOIN users ON users.id=items.user_id WHERE items.status='active' ORDER BY items.created_at DESC LIMIT 4").fetchall()
    return render_template("home.html", stats=stats, recent=recent)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name, email = request.form.get("name","").strip(), request.form.get("email","").strip().lower()
        password, role = request.form.get("password",""), request.form.get("role","")
        if len(name) < 2 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter a valid name and email address.", "danger")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
        elif role not in ROLES:
            flash("Choose a valid college role.", "danger")
        else:
            try:
                db = get_db()
                db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                           (name,email,generate_password_hash(password),role))
                db.commit()
                flash("Account created. You can now log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "danger")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email, password = request.form.get("email","").strip().lower(), request.form.get("password","")
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["csrf_token"] = secrets.token_hex(24)
            flash(f"Welcome back, {user['name']}!", "success")
            destination = request.args.get("next")
            return redirect(destination if destination and destination.startswith("/") and not destination.startswith("//") else url_for("dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("auth.html", mode="login")

@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    db = get_db()
    my_items = db.execute("SELECT * FROM items WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    my_claims = db.execute("""SELECT claims.*,items.name AS item_name,items.item_type FROM claims
        JOIN items ON items.id=claims.item_id WHERE claims.claimant_id=? ORDER BY claims.created_at DESC""", (user["id"],)).fetchall()
    notifications = db.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 8", (user["id"],)).fetchall()
    return render_template("dashboard.html", my_items=my_items, my_claims=my_claims, notifications=notifications)

@app.route("/items")
def browse_items():
    item_type = request.args.get("type", "all")
    category, colour, location, q = [request.args.get(k,"").strip() for k in ("category","colour","location","q")]
    sql = """SELECT items.*,users.name AS reporter FROM items JOIN users ON users.id=items.user_id WHERE items.status='active'"""
    params = []
    if item_type in ("lost","found"): sql += " AND item_type=?"; params.append(item_type)
    for field, value in (("category",category),("colour",colour),("location",location)):
        if value: sql += f" AND {field} LIKE ?"; params.append(f"%{value}%")
    if q:
        sql += " AND (name LIKE ? OR description LIKE ?)"; params.extend([f"%{q}%"]*2)
    sql += " ORDER BY created_at DESC"
    items = get_db().execute(sql, params).fetchall()
    return render_template("items.html", items=items, item_type=item_type,
                           filters={"category":category,"colour":colour,"location":location,"q":q})

@app.route("/items/new/<item_type>", methods=["GET","POST"])
@login_required
def new_item(item_type):
    if item_type not in ("lost","found"): abort(404)
    if request.method == "POST":
        fields = {k:request.form.get(k,"").strip() for k in ("name","category","colour","description","item_date","location","contact")}
        if not all(fields.values()) or fields["category"] not in CATEGORIES:
            flash("Please complete all required fields and choose a valid category.", "danger")
        elif not valid_date(fields["item_date"]):
            flash("Choose a valid date that is not in the future.", "danger")
        else:
            try:
                image = save_image(request.files.get("image"))
                db = get_db()
                cur = db.execute("""INSERT INTO items(user_id,item_type,name,category,colour,description,item_date,location,image,contact)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (current_user()["id"],item_type,fields["name"],fields["category"],fields["colour"],
                     fields["description"],fields["item_date"],fields["location"],image,fields["contact"]))
                db.commit()
                new_id = cur.lastrowid
                # Generate match notifications for the opposite report type.
                candidates = db.execute("SELECT * FROM items WHERE item_type=? AND status='active' AND id<>?",
                                        ("found" if item_type=="lost" else "lost",new_id)).fetchall()
                created = db.execute("SELECT * FROM items WHERE id=?", (new_id,)).fetchone()
                for candidate in candidates:
                    score = item_matches(created, candidate)
                    if score >= 40:
                        notify(created["user_id"], f"Possible match ({score}%): {candidate['name']}. Please compare details; this is not proof of ownership.", url_for("item_detail",item_id=candidate["id"]))
                        notify(candidate["user_id"], f"Possible match ({score}%): {created['name']}. Please compare details; this is not proof of ownership.", url_for("item_detail",item_id=new_id))
                flash("Your report has been submitted successfully.", "success")
                return redirect(url_for("item_detail", item_id=new_id))
            except ValueError as exc:
                flash(str(exc), "danger")
    return render_template("item_form.html", item_type=item_type)

@app.route("/items/<int:item_id>")
def item_detail(item_id):
    item = get_db().execute("SELECT items.*,users.name AS reporter FROM items JOIN users ON users.id=items.user_id WHERE items.id=?", (item_id,)).fetchone()
    if not item: abort(404)
    user = current_user()
    if item["status"] == "removed" and not (user and (user["role"] == "Admin" or user["id"] == item["user_id"])):
        abort(404)
    matches = []
    if user and item["status"] == "active":
        opposite = "found" if item["item_type"] == "lost" else "lost"
        candidates = get_db().execute("SELECT * FROM items WHERE item_type=? AND status='active' AND id<>?", (opposite,item_id)).fetchall()
        matches = sorted([(item_matches(item,c),c) for c in candidates], key=lambda x:x[0], reverse=True)[:3]
        matches = [x for x in matches if x[0] >= 30]
    existing_claim = None
    if user:
        existing_claim = get_db().execute("SELECT * FROM claims WHERE item_id=? AND claimant_id=?", (item_id,user["id"])).fetchone()
    show_contact = bool(user) and (user["role"] == "Admin" or user["id"] == item["user_id"]
        or (item["item_type"] == "lost" and item["status"] == "active")
        or bool(existing_claim and existing_claim["status"] == "approved"))
    return render_template("item_detail.html", item=item, matches=matches, existing_claim=existing_claim, show_contact=show_contact)

@app.post("/items/<int:item_id>/claim")
@login_required
def submit_claim(item_id):
    item = get_db().execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item or item["item_type"] != "found" or item["status"] != "active": abort(404)
    if item["user_id"] == current_user()["id"]:
        flash("You cannot claim an item you reported.", "warning")
        return redirect(url_for("item_detail",item_id=item_id))
    message = request.form.get("message","").strip()
    if len(message) < 15:
        flash("Please provide at least 15 characters explaining why this item belongs to you.", "danger")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO claims(item_id,claimant_id,message) VALUES(?,?,?)", (item_id,current_user()["id"],message))
            db.commit()
            notify(item["user_id"], f"A new ownership claim was submitted for {item['name']}.", url_for("review_claims"))
            admins = db.execute("SELECT id FROM users WHERE role='Admin'").fetchall()
            for admin in admins: notify(admin["id"], f"A claim needs review for {item['name']}.", url_for("review_claims"))
            flash("Your claim has been sent for review. The item is not yours until verified.", "success")
        except sqlite3.IntegrityError:
            flash("You have already submitted a claim for this item.", "warning")
    return redirect(url_for("item_detail",item_id=item_id))

@app.post("/items/<int:item_id>/found")
@login_required
def mark_found(item_id):
    db = get_db()
    item = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item or item["item_type"] != "lost" or item["status"] != "active": abort(404)
    if item["user_id"] != current_user()["id"]: abort(403)
    db.execute("UPDATE items SET status='returned' WHERE id=?", (item_id,))
    db.commit()
    flash("Glad you found it. Your listing has been removed from Browse.", "success")
    return redirect(url_for("dashboard"))

@app.post("/items/<int:item_id>/delete")
@login_required
def delete_item(item_id):
    db = get_db()
    item = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item: abort(404)
    if item["user_id"] != current_user()["id"]: abort(403)
    db.execute("DELETE FROM claims WHERE item_id=?", (item_id,))
    db.execute("DELETE FROM notifications WHERE link=?", (url_for("item_detail", item_id=item_id),))
    db.execute("DELETE FROM items WHERE id=?", (item_id,))
    db.commit()
    if item["image"]:
        (UPLOAD_DIR / item["image"]).unlink(missing_ok=True)
    flash("Listing deleted.", "success")
    return redirect(url_for("dashboard"))

@app.route("/claims")
@login_required
def review_claims():
    user = current_user()
    if user["role"] == "Admin":
        claims = get_db().execute("""SELECT claims.*,items.name AS item_name,items.user_id AS finder_id,users.name AS claimant_name
          FROM claims JOIN items ON items.id=claims.item_id JOIN users ON users.id=claims.claimant_id ORDER BY claims.created_at DESC""").fetchall()
    else:
        claims = get_db().execute("""SELECT claims.*,items.name AS item_name,items.user_id AS finder_id,users.name AS claimant_name
          FROM claims JOIN items ON items.id=claims.item_id JOIN users ON users.id=claims.claimant_id
          WHERE items.user_id=? ORDER BY claims.created_at DESC""", (user["id"],)).fetchall()
    return render_template("claims.html", claims=claims)

@app.post("/claims/<int:claim_id>/<decision>")
@login_required
def decide_claim(claim_id, decision):
    if decision not in ("approved","rejected"): abort(404)
    db = get_db()
    claim = db.execute("""SELECT claims.*,items.user_id AS finder_id,items.name AS item_name,items.id AS item_id,items.status AS item_status
        FROM claims JOIN items ON items.id=claims.item_id WHERE claims.id=?""", (claim_id,)).fetchone()
    user = current_user()
    if not claim: abort(404)
    if user["role"] != "Admin" and user["id"] != claim["finder_id"]: abort(403)
    if claim["status"] != "pending":
        flash("This claim has already been reviewed.", "warning")
    elif decision == "approved" and claim["item_status"] != "active":
        flash("This report is closed, so the claim cannot be approved.", "warning")
    else:
        db.execute("UPDATE claims SET status=? WHERE id=?", (decision,claim_id))
        if decision == "approved":
            db.execute("UPDATE items SET status='returned' WHERE id=?", (claim["item_id"],))
            db.execute("UPDATE claims SET status='rejected' WHERE item_id=? AND id<>? AND status='pending'", (claim["item_id"],claim_id))
        db.commit()
        notify(db.execute("SELECT claimant_id FROM claims WHERE id=?", (claim_id,)).fetchone()["claimant_id"],
               f"Your claim for {claim['item_name']} was {decision}.", url_for("dashboard"))
        notify(claim["finder_id"], f"A claim for {claim['item_name']} was {decision}.", url_for("review_claims"))
        flash(f"Claim {decision}.", "success")
    return redirect(url_for("review_claims"))

@app.post("/notifications/read")
@login_required
def mark_notifications_read():
    get_db().execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (current_user()["id"],))
    get_db().commit()
    flash("Notifications marked as read.", "success")
    return redirect(url_for("dashboard"))

@app.route("/complaints", methods=["GET","POST"])
@login_required
def complaints():
    db = get_db()
    if request.method == "POST":
        category, description = request.form.get("category","").strip(), request.form.get("description","").strip()
        if category not in ["Misuse or spam","Incorrect listing","Harassment or safety","Claim dispute","Other"] or len(description) < 10:
            flash("Choose a category and enter at least 10 characters.", "danger")
        else:
            db.execute("INSERT INTO complaints(user_id,category,description) VALUES(?,?,?)",
                       (current_user()["id"],category,description))
            db.commit()
            flash("Your complaint has been submitted to the administrator.", "success")
            return redirect(url_for("complaints"))
    if current_user()["role"] == "Admin":
        rows = db.execute("SELECT complaints.*,users.name AS reporter FROM complaints JOIN users ON users.id=complaints.user_id ORDER BY complaints.created_at DESC").fetchall()
    else:
        rows = db.execute("SELECT * FROM complaints WHERE user_id=? ORDER BY created_at DESC", (current_user()["id"],)).fetchall()
    return render_template("complaints.html", complaints=rows)

@app.post("/admin/complaints/<int:complaint_id>")
@admin_required
def update_complaint(complaint_id):
    status = request.form.get("status","")
    note = request.form.get("admin_note","").strip()
    if status not in ["Open","In progress","Resolved","Rejected"]: abort(400)
    db = get_db()
    complaint = db.execute("SELECT * FROM complaints WHERE id=?", (complaint_id,)).fetchone()
    if not complaint: abort(404)
    db.execute("UPDATE complaints SET status=?,admin_note=? WHERE id=?", (status,note,complaint_id))
    db.commit()
    notify(complaint["user_id"], f"Your complaint status is now: {status}.", url_for("complaints"))
    flash("Complaint updated.", "success")
    return redirect(url_for("complaints"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    stats = {
      "users": db.execute("SELECT COUNT(*) FROM users WHERE role<>'Admin'").fetchone()[0],
      "lost": db.execute("SELECT COUNT(*) FROM items WHERE item_type='lost'").fetchone()[0],
      "found": db.execute("SELECT COUNT(*) FROM items WHERE item_type='found'").fetchone()[0],
      "claims": db.execute("SELECT COUNT(*) FROM claims WHERE status='pending'").fetchone()[0],
      "complaints": db.execute("SELECT COUNT(*) FROM complaints WHERE status='Open'").fetchone()[0],
    }
    users = db.execute("SELECT id,name,email,role,created_at FROM users ORDER BY created_at DESC").fetchall()
    items = db.execute("SELECT items.*,users.name AS reporter FROM items JOIN users ON users.id=items.user_id ORDER BY items.created_at DESC LIMIT 30").fetchall()
    return render_template("admin.html", stats=stats, users=users, items=items)

@app.post("/admin/items/<int:item_id>/status")
@admin_required
def admin_item_status(item_id):
    status = request.form.get("status","")
    if status not in ["active","returned","removed"]: abort(400)
    db = get_db()
    item = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item: abort(404)
    db.execute("UPDATE items SET status=? WHERE id=?", (status,item_id))
    db.commit()
    notify(item["user_id"], f"Administrator updated your report '{item['name']}' to {status}.", url_for("dashboard"))
    flash("Listing status updated.", "success")
    return redirect(url_for("admin_dashboard"))

@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You do not have permission to access this page."), 403

@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="The page or item could not be found."), 404

@app.errorhandler(413)
def too_large(_error):
    return render_template("error.html", code=413, message="That image is over 5 MB. Choose a smaller one."), 413

@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message=getattr(error, "description", "Invalid request.")), 400

init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="127.0.0.1", port=5000)
