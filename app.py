from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os
from datetime import datetime
from reportlab.pdfgen import canvas

app = Flask(__name__)

# ---- Config (safe defaults; override via env if you want) ----
app.secret_key = os.environ.get("SECRET_KEY", "change-this-in-prod")
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///ieee.db')
app.config['UPLOAD_FOLDER'] = os.environ.get('UPLOAD_DIR', 'uploads')
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "png", "jpg", "jpeg"}

def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0

def allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

db = SQLAlchemy(app)

# ---------------- Database Models ----------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True)
    password = db.Column(db.String(255))           # stored as a salted hash, never plaintext
    role = db.Column(db.String(20))                # 'vp', 'president', 'gs', 'treasurer'

class Nomination(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    student_id = db.Column(db.String(50))
    ieee_no = db.Column(db.String(50))
    date = db.Column(db.String(50))
    team = db.Column(db.String(50))
    department = db.Column(db.String(50))
    remarks = db.Column(db.String(200))

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String(50))
    day = db.Column(db.String(50))
    name = db.Column(db.String(100))
    venue = db.Column(db.String(100))
    budget = db.Column(db.Float)

class TreasurerRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    total_budget = db.Column(db.Float)
    remaining_budget = db.Column(db.Float)  # per-row simple remaining
    usage_name = db.Column(db.String(100))
    usage_amount = db.Column(db.Float)
    date = db.Column(db.String(50))
    day = db.Column(db.String(50))

class WIE(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    student_id = db.Column(db.String(50))
    ieee_no = db.Column(db.String(50))
    position = db.Column(db.String(20))
    department = db.Column(db.String(50))

class RecordKeeping(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200))

class Documentation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200))

# ---------------- Helpers ----------------
def role_required(*roles):
    def decorator(f):
        def wrapper(*args, **kwargs):
            if session.get('role') not in roles:
                flash("Access Denied!", "danger")
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        wrapper.__name__ = f.__name__
        return wrapper
    return decorator

def display_name_for(role: str) -> str:
    mapping = {
        "president": "President Abdullah",
        "vp": "Vice President Talha",
        "gs": "General Secretary Maryam",
        "treasurer": "Treasurer Ahmed",
    }
    return mapping.get(role, "Guest")

# ---------------- Routes ----------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session["role"] = user.role
            session["username"] = user.username
            session["role_display"] = display_name_for(user.role)
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid Credentials", "danger")
    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if not session.get("username"):
        return redirect(url_for("login"))
    return render_template("dashboard.html", role=session.get("role"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# -------- Change Password --------
@app.route("/change_password", methods=["GET","POST"])
def change_password():
    if not session.get("username"):
        return redirect(url_for("login"))
    if request.method == "POST":
        current = request.form.get("current_password","").strip()
        new = request.form.get("new_password","").strip()
        confirm = request.form.get("confirm_password","").strip()
        user = User.query.filter_by(username=session.get("username")).first()
        if not user or not check_password_hash(user.password, current):
            flash("Current password is incorrect.", "danger")
            return redirect(url_for("change_password"))
        if not new or new != confirm:
            flash("New passwords do not match.", "warning")
            return redirect(url_for("change_password"))
        user.password = generate_password_hash(new)
        db.session.commit()
        flash("Password updated successfully.", "success")
        return redirect(url_for("dashboard"))
    return render_template("change_password.html", role=session.get("role"))

# -------- Serve Uploaded Files --------
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    if not session.get("username"):
        return redirect(url_for("login"))
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=False)

# -------- Nominations --------
@app.route("/nominations")
@role_required("vp", "president")
def nominations():
    data = Nomination.query.all()
    return render_template("nomination.html", data=data)

@app.route("/add_nomination", methods=["POST"])
@role_required("vp", "president")
def add_nomination():
    new_nom = Nomination(
        name=request.form["name"],
        student_id=request.form["student_id"],
        ieee_no=request.form["ieee_no"],
        date=request.form["date"],
        team=request.form["team"],
        department=request.form["department"],
        remarks=request.form.get("remarks", "")
    )
    db.session.add(new_nom)
    db.session.commit()
    return redirect(url_for("nominations"))

@app.route("/delete_nomination/<int:id>")
@role_required("vp", "president")
def delete_nomination(id):
    Nomination.query.filter_by(id=id).delete()
    db.session.commit()
    return redirect(url_for("nominations"))

# -------- Events --------
@app.route("/events")
@role_required("vp", "president", "gs")
def events():
    data = Event.query.all()
    return render_template("events.html", data=data)

@app.route("/add_event", methods=["POST"])
@role_required("vp", "president", "gs")
def add_event():
    new_event = Event(
        date=request.form["date"],
        day=request.form["day"],
        name=request.form["name"],
        venue=request.form["venue"],
        budget=_to_float(request.form.get("budget"))
    )
    db.session.add(new_event)
    db.session.commit()
    return redirect(url_for("events"))

@app.route("/delete_event/<int:id>")
@role_required("vp", "president", "gs")
def delete_event(id):
    Event.query.filter_by(id=id).delete()
    db.session.commit()
    return redirect(url_for("events"))

# -------- Treasurer --------
@app.route("/treasurer")
@role_required("vp", "president", "treasurer")
def treasurer():
    data = TreasurerRecord.query.all()
    total_budget_sum = sum(r.total_budget or 0 for r in data)
    total_spent_sum  = sum(r.usage_amount or 0 for r in data)
    remaining_sum    = total_budget_sum - total_spent_sum
    return render_template("treasurer.html", data=data,
                           total_budget_sum=total_budget_sum,
                           total_spent_sum=total_spent_sum,
                           remaining_sum=remaining_sum)

@app.route("/add_treasurer", methods=["POST"])
@role_required("vp", "president", "treasurer")
def add_treasurer():
    total_budget = _to_float(request.form.get("total_budget"))
    usage_amount = _to_float(request.form.get("usage_amount"))
    remaining = total_budget - usage_amount
    record = TreasurerRecord(
        total_budget=total_budget,
        remaining_budget=remaining,
        usage_name=request.form["usage_name"],
        usage_amount=usage_amount,
        date=request.form["date"],
        day=request.form["day"]
    )
    db.session.add(record)
    db.session.commit()
    return redirect(url_for("treasurer"))

@app.route("/delete_treasurer/<int:id>")
@role_required("vp", "president", "treasurer")
def delete_treasurer(id):
    TreasurerRecord.query.filter_by(id=id).delete()
    db.session.commit()
    return redirect(url_for("treasurer"))

# -------- WIE --------
@app.route("/wie")
@role_required("vp", "president")
def wie():
    data = WIE.query.all()
    return render_template("wie.html", data=data)

@app.route("/add_wie", methods=["POST"])
@role_required("vp", "president")
def add_wie():
    record = WIE(
        name=request.form["name"],
        student_id=request.form["student_id"],
        ieee_no=request.form["ieee_no"],
        position=request.form["position"],
        department=request.form["department"]
    )
    db.session.add(record)
    db.session.commit()
    return redirect(url_for("wie"))

@app.route("/delete_wie/<int:id>")
@role_required("vp", "president")
def delete_wie(id):
    WIE.query.filter_by(id=id).delete()
    db.session.commit()
    return redirect(url_for("wie"))

# ===================== EVENTS » RECORD KEEPING =====================
@app.route("/events/record-keeping")
@role_required("vp", "president", "gs")
def events_record_keeping():
    files = RecordKeeping.query.all()
    return render_template("events/record_keeping.html", files=files)

@app.route("/events/record-keeping/upload", methods=["POST"])
@role_required("vp", "president", "gs")
def events_record_keeping_upload():
    file = request.files.get("file")
    if not file or file.filename == "":
        flash("No file selected.", "warning")
        return redirect(url_for("events_record_keeping"))
    if not allowed(file.filename):
        flash("File type not allowed.", "danger")
        return redirect(url_for("events_record_keeping"))
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    file.save(filepath)
    db.session.add(RecordKeeping(filename=filename))
    db.session.commit()
    flash("File uploaded.", "success")
    return redirect(url_for("events_record_keeping"))

@app.route("/events/record-keeping/delete/<int:id>")
@role_required("vp", "president", "gs")
def events_record_keeping_delete(id):
    file = RecordKeeping.query.get(id)
    if file:
        path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        if os.path.exists(path):
            os.remove(path)
        db.session.delete(file)
        db.session.commit()
        flash("File deleted.", "success")
    return redirect(url_for("events_record_keeping"))

# ===================== EVENTS » DOCUMENTATION =====================
@app.route("/events/documentation")
@role_required("vp", "president", "gs")
def events_documentation():
    files = Documentation.query.all()
    return render_template("events/documentation.html", files=files)

@app.route("/events/documentation/upload", methods=["POST"])
@role_required("vp", "president", "gs")
def events_documentation_upload():
    file = request.files.get("file")
    if not file or file.filename == "":
        flash("No file selected.", "warning")
        return redirect(url_for("events_documentation"))
    if not allowed(file.filename):
        flash("File type not allowed.", "danger")
        return redirect(url_for("events_documentation"))
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    file.save(filepath)
    db.session.add(Documentation(filename=filename))
    db.session.commit()
    flash("File uploaded.", "success")
    return redirect(url_for("events_documentation"))

@app.route("/events/documentation/delete/<int:id>")
@role_required("vp", "president", "gs")
def events_documentation_delete(id):
    file = Documentation.query.get(id)
    if file:
        path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        if os.path.exists(path):
            os.remove(path)
        db.session.delete(file)
        db.session.commit()
        flash("File deleted.", "success")
    return redirect(url_for("events_documentation"))

# ===================== EVENTS » REPORTS =====================
@app.route("/events/reports")
@role_required("vp", "president", "gs")
def events_reports():
    return render_template("events/reports.html")

@app.route("/events/reports/generate")
@role_required("vp", "president", "gs")
def events_reports_generate():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], "report.pdf")
    events = Event.query.all()
    nominations = Nomination.query.all()
    records = TreasurerRecord.query.all()
    wie_members = WIE.query.all()
    total_budget = sum(r.total_budget or 0 for r in records)
    total_spent = sum(r.usage_amount or 0 for r in records)

    c = canvas.Canvas(file_path)
    y = 800
    def line(text, dy=18, font="Helvetica", size=11):
        nonlocal y
        if y < 60:
            c.showPage()
            y = 800
        c.setFont(font, size)
        c.drawString(60, y, text)
        y -= dy

    line("IEEE NUTECH Student Branch - Management Report", 24, "Helvetica-Bold", 15)
    line(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", 28)
    line(f"Events held: {len(events)}", 16, "Helvetica-Bold")
    for e in events:
        line(f"  {e.date} ({e.day}) - {e.name}, {e.venue}, budget {e.budget or 0:.0f}")
    line("", 10)
    line(f"Nominations: {len(nominations)}", 16, "Helvetica-Bold")
    for n in nominations:
        line(f"  {n.name} ({n.student_id}) - {n.team}, {n.department}")
    line("", 10)
    line("Treasurer summary", 16, "Helvetica-Bold")
    line(f"  Total budget: {total_budget:.0f}")
    line(f"  Total spent: {total_spent:.0f}")
    line(f"  Remaining: {total_budget - total_spent:.0f}")
    line("", 10)
    line(f"WIE members: {len(wie_members)}", 16, "Helvetica-Bold")
    for w in wie_members:
        line(f"  {w.name} ({w.student_id}) - {w.position}, {w.department}")
    c.showPage()
    c.save()
    return send_from_directory(app.config["UPLOAD_FOLDER"], "report.pdf", as_attachment=True)

# ---- Backward-compatible redirects (keep old endpoint names) ----
@app.route("/record_keeping", endpoint="record_keeping")
def record_keeping_redirect():
    return redirect(url_for("events_record_keeping"))

@app.route("/upload_record", methods=["POST"], endpoint="upload_record")
def upload_record_redirect():
    return redirect(url_for("events_record_keeping_upload"))

@app.route("/delete_record/<int:id>", endpoint="delete_record")
def delete_record_redirect(id):
    return redirect(url_for("events_record_keeping_delete", id=id))

@app.route("/documentation", endpoint="documentation")
def documentation_redirect():
    return redirect(url_for("events_documentation"))

@app.route("/upload_doc", methods=["POST"], endpoint="upload_doc")
def upload_doc_redirect():
    return redirect(url_for("events_documentation_upload"))

@app.route("/delete_doc/<int:id>", endpoint="delete_doc")
def delete_doc_redirect(id):
    return redirect(url_for("events_documentation_delete", id=id))

@app.route("/generate_report", endpoint="generate_report")
def generate_report_redirect():
    return redirect(url_for("events_reports_generate"))

# -------- Update Profile Name (fixes BuildError) --------
@app.route("/update_profile_name", methods=["POST"])
def update_profile_name():
    if "username" not in session or "role" not in session:
        flash("You need to log in first.", "danger")
        return redirect(url_for("login"))

    first = request.form.get("first_name", "").strip()
    last = request.form.get("last_name", "").strip()
    display = request.form.get("display_name", "").strip()

    new_username = display or " ".join([first, last]).strip() or first or last
    if not new_username:
        flash("Please provide at least one of: Display Name, First Name, or Last Name.", "warning")
        return redirect(url_for("dashboard"))

    current_username = session["username"]
    current_role = session["role"]

    user = User.query.filter_by(username=current_username, role=current_role).first()
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("dashboard"))

    user.username = new_username
    db.session.commit()

    session["username"] = new_username
    flash("Profile name updated successfully!", "success")
    return redirect(url_for("dashboard"))

# -------- DB init (Flask 3.x safe) --------
def init_db():
    db.create_all()
    if not User.query.first():
        db.session.add_all([
            User(username="vp",        password=generate_password_hash(os.environ.get("SEED_PASSWORD", "change-me")), role="vp"),
            User(username="president", password=generate_password_hash(os.environ.get("SEED_PASSWORD", "change-me")), role="president"),
            User(username="gs",        password=generate_password_hash(os.environ.get("SEED_PASSWORD", "change-me")), role="gs"),
            User(username="treasurer", password=generate_password_hash(os.environ.get("SEED_PASSWORD", "change-me")), role="treasurer"),
        ])
        db.session.commit()

# Create tables and seed role accounts on startup (works under gunicorn too)
with app.app_context():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    init_db()

if __name__ == "__main__":
    # Convert postgres:// to postgresql+psycopg2:// if needed
    url = app.config['SQLALCHEMY_DATABASE_URI']
    if url.startswith("postgres://"):
        app.config['SQLALCHEMY_DATABASE_URI'] = url.replace("postgres://", "postgresql+psycopg2://", 1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    with app.app_context():
        init_db()
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
