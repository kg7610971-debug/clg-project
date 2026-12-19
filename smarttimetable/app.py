
import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, render_template_string,
    request, redirect, url_for, session, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash


# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY",
    "smart-timetable-change-this-secret-key"
)
app.permanent_session_lifetime = timedelta(days=7)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "users.db")

DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday"
]

TIME_SLOTS = [
    "09:00 - 10:00",
    "10:00 - 11:00",
    "11:00 - 12:00",
    "12:00 - 01:00",
    "01:00 - 02:00",
    "02:00 - 03:00",
    "03:00 - 04:00",
    "04:00 - 05:00"
]


# ============================================================
# DATABASE HELPERS
# ============================================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def columns(conn, table):
    return {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    }


def add_column(conn, table, name, definition):
    if name not in columns(conn, table):
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
        )


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # USERS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            phone TEXT,
            course TEXT,
            semester TEXT,
            department TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Add missing columns to older users table
    user_columns = {
        "username": "TEXT",
        "email": "TEXT",
        "phone": "TEXT",
        "course": "TEXT",
        "semester": "TEXT",
        "department": "TEXT",
        "created_at": "TEXT"
    }

    for name, definition in user_columns.items():
        add_column(conn, "users", name, definition)

    # SUBJECTS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT,
            semester TEXT,
            course_id INTEGER,
            department TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    for name, definition in {
        "code": "TEXT",
        "semester": "TEXT",
        "course_id": "INTEGER",
        "department": "TEXT",
        "created_at": "TEXT"
    }.items():
        add_column(conn, "subjects", name, definition)

    # COURSES
    cur.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            code TEXT,
            duration TEXT,
            department TEXT
        )
    """)

    # BLOCKS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS blocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT
        )
    """)

    # ROOMS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            room_type TEXT DEFAULT 'Classroom',
            capacity INTEGER DEFAULT 60,
            block_id INTEGER,
            course_id INTEGER,
            UNIQUE(name, block_id)
        )
    """)

    for name, definition in {
        "room_type": "TEXT DEFAULT 'Classroom'",
        "capacity": "INTEGER DEFAULT 60",
        "block_id": "INTEGER",
        "course_id": "INTEGER"
    }.items():
        add_column(conn, "rooms", name, definition)

    # ROOM TYPES
    cur.execute("""
        CREATE TABLE IF NOT EXISTS room_types (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    # ACADEMIC YEARS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS academic_years (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year TEXT UNIQUE NOT NULL,
            is_active INTEGER DEFAULT 0
        )
    """)

    # TIMETABLE
    cur.execute("""
        CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            class_name TEXT,
            subject_id INTEGER,
            faculty_id INTEGER,
            room_id INTEGER,
            academic_year TEXT DEFAULT '2026-2027',
            date TEXT,
            block_id INTEGER,
            course_id INTEGER,
            semester TEXT,
            status TEXT DEFAULT 'Scheduled',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    timetable_columns = {
        "class_name": "TEXT",
        "subject_id": "INTEGER",
        "faculty_id": "INTEGER",
        "room_id": "INTEGER",
        "academic_year": "TEXT DEFAULT '2026-2027'",
        "date": "TEXT",
        "block_id": "INTEGER",
        "course_id": "INTEGER",
        "semester": "TEXT",
        "status": "TEXT DEFAULT 'Scheduled'",
        "created_at": "TEXT"
    }

    for name, definition in timetable_columns.items():
        add_column(conn, "timetable", name, definition)

    # ATTENDANCE
    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER,
            timetable_id INTEGER,
            attendance_date TEXT NOT NULL,
            status TEXT DEFAULT 'Present',
            marked_by INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    for name, definition in {
        "subject_id": "INTEGER",
        "timetable_id": "INTEGER",
        "attendance_date": "TEXT",
        "status": "TEXT DEFAULT 'Present'",
        "marked_by": "INTEGER",
        "created_at": "TEXT"
    }.items():
        add_column(conn, "attendance", name, definition)

    # NOTICES
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            audience TEXT DEFAULT 'All',
            course_id INTEGER,
            created_by INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ASSIGNMENTS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            subject_id INTEGER,
            faculty_id INTEGER,
            course_id INTEGER,
            semester TEXT,
            due_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # SUPPORT REQUESTS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS support_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            subject TEXT,
            message TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # LEAVE REQUESTS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            faculty_id INTEGER NOT NULL,
            leave_date TEXT,
            reason TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # SYSTEM SETTINGS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS system_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            setting_key TEXT UNIQUE NOT NULL,
            setting_value TEXT
        )
    """)

    # Default room types
    for room_type in [
        "Classroom", "Lab", "Computer Lab",
        "Seminar Hall", "Library"
    ]:
        cur.execute(
            "INSERT OR IGNORE INTO room_types(name) VALUES(?)",
            (room_type,)
        )

    # Default academic year
    cur.execute("""
        INSERT OR IGNORE INTO academic_years(year, is_active)
        VALUES('2026-2027', 1)
    """)

    # Default blocks
    cur.execute("""
        INSERT OR IGNORE INTO blocks(name, description)
        VALUES('Main Block', 'Main academic building')
    """)

    # Default settings
    defaults = {
        "system_name": "Smart Timetable",
        "college_name": "Institute of Technology and Management",
        "academic_year": "2026-2027"
    }

    for key, value in defaults.items():
        cur.execute("""
            INSERT OR IGNORE INTO system_settings
            (setting_key, setting_value)
            VALUES(?, ?)
        """, (key, value))

    # Default admin only when no admin exists
    admin = cur.execute(
        "SELECT id FROM users WHERE role='admin' LIMIT 1"
    ).fetchone()

    if not admin:
        cur.execute("""
            INSERT INTO users
            (name, username, email, password, role)
            VALUES (?, ?, ?, ?, ?)
        """, (
            "Administrator",
            "admin",
            "admin@smarttimetable.local",
            generate_password_hash("Admin@123"),
            "admin"
        ))

    conn.commit()
    conn.close()


# ============================================================
# GENERAL HELPERS
# ============================================================

def setting(key, default=""):
    conn = get_db()
    row = conn.execute(
        "SELECT setting_value FROM system_settings WHERE setting_key=?",
        (key,)
    ).fetchone()
    conn.close()
    return row["setting_value"] if row else default


def current_user():
    if "user_id" not in session:
        return None

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()
    conn.close()
    return user


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))

            if session.get("role") not in roles:
                abort(403)

            return function(*args, **kwargs)
        return decorator
    return decorator


def get_dropdown_data():
    conn = get_db()

    data = {
        "faculty": conn.execute(
            "SELECT id, name FROM users WHERE role='faculty' ORDER BY name"
        ).fetchall(),

        "students": conn.execute(
            "SELECT id, name, course, semester FROM users "
            "WHERE role='student' ORDER BY name"
        ).fetchall(),

        "subjects": conn.execute(
            "SELECT * FROM subjects ORDER BY name"
        ).fetchall(),

        "rooms": conn.execute("""
            SELECT rooms.*, blocks.name AS block_name
            FROM rooms
            LEFT JOIN blocks ON rooms.block_id=blocks.id
            ORDER BY rooms.name
        """).fetchall(),

        "blocks": conn.execute(
            "SELECT * FROM blocks ORDER BY name"
        ).fetchall(),

        "courses": conn.execute(
            "SELECT * FROM courses ORDER BY name"
        ).fetchall(),

        "years": conn.execute(
            "SELECT * FROM academic_years ORDER BY year DESC"
        ).fetchall(),

        "days": DAYS,
        "time_slots": TIME_SLOTS
    }

    conn.close()
    return data


def get_timetable_query(where="", params=()):
    conn = get_db()

    sql = """
        SELECT
            t.*,
            s.name AS subject_name,
            s.code AS subject_code,
            u.name AS faculty_name,
            r.name AS room_name,
            r.room_type AS room_type,
            b.name AS block_name,
            c.name AS course_name
        FROM timetable t
        LEFT JOIN subjects s ON t.subject_id=s.id
        LEFT JOIN users u ON t.faculty_id=u.id
        LEFT JOIN rooms r ON t.room_id=r.id
        LEFT JOIN blocks b ON t.block_id=b.id
        LEFT JOIN courses c ON t.course_id=c.id
    """

    if where:
        sql += " WHERE " + where

    sql += """
        ORDER BY
            CASE t.day
                WHEN 'Monday' THEN 1
                WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3
                WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5
                WHEN 'Saturday' THEN 6
                ELSE 7
            END,
            t.time_slot
    """

    result = conn.execute(sql, params).fetchall()
    conn.close()
    return result


def get_conflict(day, time_slot, academic_year, date,
                 faculty_id=None, room_id=None,
                 course_id=None, semester=None,
                 exclude_id=None):

    conn = get_db()

    sql = """
        SELECT t.* FROM timetable t
        WHERE t.day=?
        AND t.time_slot=?
        AND COALESCE(t.academic_year, '')=?
        AND COALESCE(t.date, '')=?
        AND t.status='Scheduled'
    """

    params = [day, time_slot, academic_year, date]

    if exclude_id:
        sql += " AND t.id != ?"
        params.append(exclude_id)

    conflicts = []

    if faculty_id:
        row = conn.execute(
            sql + " AND t.faculty_id=?",
            params + [faculty_id]
        ).fetchone()
        if row:
            conflicts.append("This faculty member already has a lecture.")

    if room_id:
        row = conn.execute(
            sql + " AND t.room_id=?",
            params + [room_id]
        ).fetchone()
        if row:
            conflicts.append("This room is already occupied.")

    if course_id:
        row = conn.execute(
            sql + """
            AND t.course_id=?
            AND COALESCE(t.semester, '')=?
            """,
            params + [course_id, semester or ""]
        ).fetchone()

        if row:
            conflicts.append(
                "This course and semester already have a lecture."
            )

    conn.close()
    return conflicts


# ============================================================
# LOGIN / LOGOUT / REGISTRATION
# ============================================================

@app.route("/")
def home():
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("admin_dashboard"))
        if session.get("role") == "faculty":
            return redirect(url_for("faculty_dashboard"))
        return redirect(url_for("student_dashboard"))

    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "").strip().lower()

        conn = get_db()
        user = conn.execute("""
            SELECT * FROM users
            WHERE (username=? OR email=?)
            AND LOWER(role)=?
        """, (identity, identity, selected_role)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["role"] = user["role"].lower()
            session["name"] = user["name"]

            flash("Login successful.", "success")
            return redirect(url_for("home"))

        flash("Invalid username, password or role.", "error")

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Login | Smart Timetable</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            *{box-sizing:border-box}
            body{
                margin:0;background:#f1effb;
                font-family:Arial,sans-serif;
                min-height:100vh;display:flex;
                justify-content:center;align-items:center
            }
            .login{
                background:white;width:380px;max-width:92%;
                padding:35px;border-radius:18px;
                box-shadow:0 12px 35px #0001
            }
            h2{color:#5944b8;text-align:center}
            input,select{
                width:100%;padding:13px;margin:9px 0;
                border:1px solid #ddd;border-radius:8px
            }
            button{
                width:100%;padding:13px;border:0;
                border-radius:8px;background:#5944b8;
                color:white;font-weight:bold;cursor:pointer
            }
            .msg{padding:10px;border-radius:7px;background:#f4eaff}
            a{color:#5944b8}
        </style>
    </head>
    <body>
        <div class="login">
            <h2>Smart Timetable</h2>
            <p style="text-align:center;color:#777">Login to your account</p>
            {% with messages=get_flashed_messages(with_categories=true) %}
                {% for category,message in messages %}
                    <div class="msg">{{ message }}</div>
                {% endfor %}
            {% endwith %}
            <form method="POST">
                <input name="identity" placeholder="Username or Email" required>
                <input type="password" name="password" placeholder="Password" required>
                <select name="role" required>
                    <option value="">Select Role</option>
                    <option value="admin">Admin</option>
                    <option value="faculty">Faculty</option>
                    <option value="student">Student</option>
                </select>
                <button type="submit">Login</button>
            </form>
            <p style="text-align:center">
                <a href="{{ url_for('register') }}">Create Faculty/Student Account</a>
            </p>
            <p style="text-align:center">
                <a href="{{ url_for('forgot_password') }}">Forgot Password?</a>
            </p>
        </div>
    </body>
    </html>
    """)


@app.route("/register", methods=["GET", "POST"])
def register():
    data = get_dropdown_data()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "").lower()
        course = request.form.get("course", "").strip()
        semester = request.form.get("semester", "").strip()

        if not name or not username or not email or not password:
            flash("Please fill all required fields.", "error")
        elif role not in ("faculty", "student"):
            flash("Only faculty and student registration is allowed.", "error")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
        else:
            conn = get_db()
            try:
                conn.execute("""
                    INSERT INTO users
                    (name, username, email, password, role, course, semester)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    name, username, email,
                    generate_password_hash(password),
                    role, course, semester
                ))
                conn.commit()
                flash("Registration successful. Please login.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Username or email already exists.", "error")
            finally:
                conn.close()

    return render_template_string("""
    <h2>Create Account</h2>
    {% with messages=get_flashed_messages(with_categories=true) %}
      {% for category,message in messages %}<p>{{ message }}</p>{% endfor %}
    {% endwith %}
    <form method="POST">
        <input name="name" placeholder="Full Name" required>
        <input name="username" placeholder="Username" required>
        <input type="email" name="email" placeholder="Email" required>
        <input type="password" name="password" placeholder="Password (minimum 8 characters)" required>
        <select name="role" required>
            <option value="">Select Role</option>
            <option value="faculty">Faculty</option>
            <option value="student">Student</option>
        </select>
        <select name="course">
            <option value="">Select Course</option>
            {% for c in data.courses %}
                <option value="{{ c.name }}">{{ c.name }}</option>
            {% endfor %}
        </select>
        <input name="semester" placeholder="Semester">
        <button type="submit">Register</button>
    </form>
    <a href="{{ url_for('login') }}">Back to Login</a>
    """, data=data)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        message = request.form.get("message", "").strip()

        if email and message:
            conn = get_db()
            conn.execute("""
                INSERT INTO support_requests(name,email,subject,message)
                VALUES(?,?,?,?)
            """, (
                email, email, "Password Recovery", message
            ))
            conn.commit()
            conn.close()
            flash("Your request has been sent to the administrator.", "success")
            return redirect(url_for("login"))

    return render_template_string("""
        <h2>Password Help</h2>
        {% with messages=get_flashed_messages(with_categories=true) %}
          {% for category,message in messages %}<p>{{ message }}</p>{% endfor %}
        {% endwith %}
        <form method="POST">
            <input type="email" name="email" placeholder="Your registered email" required>
            <textarea name="message" placeholder="Describe your problem" required></textarea>
            <button type="submit">Submit Request</button>
        </form>
        <a href="{{ url_for('login') }}">Back to Login</a>
    """)


# ============================================================
# ADMIN DASHBOARD
# ============================================================

@app.route("/admin")
@app.route("/admin/dashboard")
@login_required
@role_required("admin")
def admin_dashboard():
    conn = get_db()

    stats = {
        "students": conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='student'"
        ).fetchone()[0],

        "faculty": conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='faculty'"
        ).fetchone()[0],

        "subjects": conn.execute(
            "SELECT COUNT(*) FROM subjects"
        ).fetchone()[0],

        "rooms": conn.execute(
            "SELECT COUNT(*) FROM rooms"
        ).fetchone()[0],

        "timetables": conn.execute(
            "SELECT COUNT(*) FROM timetable"
        ).fetchone()[0],

        "requests": conn.execute(
            "SELECT COUNT(*) FROM support_requests WHERE status='Pending'"
        ).fetchone()[0]
    }

    conn.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Admin Dashboard</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            *{box-sizing:border-box}
            body{margin:0;background:#f3f5fb;font-family:Arial;color:#242b3d}
            header{background:white;padding:20px 30px;display:flex;justify-content:space-between}
            .sidebar{
                position:fixed;left:0;top:65px;bottom:0;width:225px;
                background:#263b80;padding:20px;overflow:auto
            }
            .sidebar a{
                display:block;color:white;text-decoration:none;
                padding:12px;margin:5px 0;border-radius:7px
            }
            .sidebar a:hover{background:#40579f}
            main{margin-left:245px;padding:30px}
            .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:18px}
            .card{background:white;padding:24px;border-radius:12px;box-shadow:0 3px 15px #00008}
            .number{font-size:30px;font-weight:bold;color:#263b80}
            .actions{display:flex;flex-wrap:wrap;gap:12px;margin-top:25px}
            .actions a{background:white;padding:16px;border-radius:9px;color:#263b80;text-decoration:none}
            @media(max-width:700px){
                .sidebar{position:static;width:100%;display:flex;flex-wrap:wrap}
                main{margin:0;padding:15px}
                header{padding:15px}
            }
        </style>
    </head>
    <body>
        <header>
            <b>{{ college }}</b>
            <span>Welcome, {{ name }} | <a href="{{ url_for('logout') }}">Logout</a></span>
        </header>
        <nav class="sidebar">
            <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
            <a href="{{ url_for('admin_users') }}">Manage Users</a>
            <a href="{{ url_for('admin_timetable') }}">Create Timetable</a>
            <a href="{{ url_for('admin_subjects') }}">Subjects</a>
            <a href="{{ url_for('admin_rooms') }}">Rooms</a>
            <a href="{{ url_for('admin_courses') }}">Courses</a>
            <a href="{{ url_for('admin_blocks') }}">Blocks</a>
            <a href="{{ url_for('admin_reports') }}">Reports</a>
            <a href="{{ url_for('admin_requests') }}">Help Requests</a>
            <a href="{{ url_for('admin_settings') }}">Settings</a>
        </nav>
        <main>
            <h2>Admin Dashboard</h2>
            <div class="cards">
                {% for label,value in stats.items() %}
                    <div class="card">
                        <div>{{ label|title }}</div>
                        <div class="number">{{ value }}</div>
                    </div>
                {% endfor %}
            </div>
            <h3>Quick Actions</h3>
            <div class="actions">
                <a href="{{ url_for('admin_users') }}">Manage Users</a>
                <a href="{{ url_for('admin_timetable') }}">Create Timetable</a>
                <a href="{{ url_for('admin_subjects') }}">Add Subject</a>
                <a href="{{ url_for('admin_rooms') }}">Add Room</a>
                <a href="{{ url_for('admin_courses') }}">Add Course</a>
                <a href="{{ url_for('admin_blocks') }}">Add Block</a>
            </div>
        </main>
    </body>
    </html>
    """, stats=stats, name=session.get("name"), college=setting("college_name"))


# ============================================================
# ADMIN: MANAGE USERS
# ============================================================

@app.route("/admin/users", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_users():
    if request.method == "POST":
        action = request.form.get("action", "add")

        if action == "add":
            name = request.form.get("name", "").strip()
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            role = request.form.get("role", "").lower()
            course = request.form.get("course", "").strip()
            semester = request.form.get("semester", "").strip()
            phone = request.form.get("phone", "").strip()
            department = request.form.get("department", "").strip()

            if not name or not username or not email or not password:
                flash("Please complete all required fields.", "error")
            elif role not in ("faculty", "student", "admin"):
                flash("Invalid user role.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            else:
                conn = get_db()
                try:
                    conn.execute("""
                        INSERT INTO users
                        (name,username,email,password,role,course,semester,phone,department)
                        VALUES(?,?,?,?,?,?,?,?,?)
                    """, (
                        name, username, email,
                        generate_password_hash(password),
                        role, course, semester, phone, department
                    ))
                    conn.commit()
                    flash("User added successfully.", "success")
                except sqlite3.IntegrityError:
                    flash("Username or email already exists.", "error")
                finally:
                    conn.close()

        elif action == "delete":
            user_id = request.form.get("user_id", type=int)

            if user_id == session.get("user_id"):
                flash("You cannot delete your own account.", "error")
            elif user_id:
                conn = get_db()
                conn.execute(
                    "DELETE FROM attendance WHERE student_id=? OR marked_by=?",
                    (user_id, user_id)
                )
                conn.execute(
                    "DELETE FROM timetable WHERE faculty_id=?",
                    (user_id,)
                )
                conn.execute(
                    "DELETE FROM leave_requests WHERE faculty_id=?",
                    (user_id,)
                )
                conn.execute(
                    "DELETE FROM users WHERE id=?",
                    (user_id,)
                )
                conn.commit()
                conn.close()
                flash("User deleted.", "success")

        return redirect(url_for("admin_users"))

    conn = get_db()
    users = conn.execute(
        "SELECT * FROM users ORDER BY role,name"
    ).fetchall()
    conn.close()

    return render_template(
        "admin_add_user.html",
        users=users,
        data=get_dropdown_data(),
        name=session.get("name")
    )


# ============================================================
# ADMIN: SUBJECTS
# ============================================================

@app.route("/admin/subjects", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_subjects():
    conn = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip()
        semester = request.form.get("semester", "").strip()
        course_id = request.form.get("course_id", type=int)
        department = request.form.get("department", "").strip()

        if name:
            conn.execute("""
                INSERT INTO subjects(name,code,semester,course_id,department)
                VALUES(?,?,?,?,?)
            """, (name, code, semester, course_id, department))
            conn.commit()
            flash("Subject added successfully.", "success")

        conn.close()
        return redirect(url_for("admin_subjects"))

    subjects = conn.execute("""
        SELECT s.*, c.name AS course_name
        FROM subjects s
        LEFT JOIN courses c ON s.course_id=c.id
        ORDER BY s.name
    """).fetchall()

    courses = conn.execute(
        "SELECT * FROM courses ORDER BY name"
    ).fetchall()

    conn.close()

    return render_template_string("""
    <h2>Manage Subjects</h2>
    <form method="POST">
        <input name="name" placeholder="Subject Name" required>
        <input name="code" placeholder="Subject Code">
        <input name="semester" placeholder="Semester">
        <select name="course_id">
            <option value="">Select Course</option>
            {% for c in courses %}
                <option value="{{ c.id }}">{{ c.name }}</option>
            {% endfor %}
        </select>
        <input name="department" placeholder="Department">
        <button>Add Subject</button>
    </form>
    <h3>All Subjects</h3>
    {% for s in subjects %}
        <p>{{ s.name }} | {{ s.code or '-' }} | {{ s.course_name or 'All Courses' }}
        <form method="POST" action="{{ url_for('delete_subject',subject_id=s.id) }}">
            <button>Delete</button>
        </form></p>
    {% endfor %}
    <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, subjects=subjects, courses=courses)


@app.route("/admin/subjects/delete/<int:subject_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_subject(subject_id):
    conn = get_db()
    conn.execute("DELETE FROM timetable WHERE subject_id=?", (subject_id,))
    conn.execute("DELETE FROM attendance WHERE subject_id=?", (subject_id,))
    conn.execute("DELETE FROM assignments WHERE subject_id=?", (subject_id,))
    conn.execute("DELETE FROM subjects WHERE id=?", (subject_id,))
    conn.commit()
    conn.close()
    flash("Subject deleted.", "success")
    return redirect(url_for("admin_subjects"))


# ============================================================
# ADMIN: BLOCKS
# ============================================================

@app.route("/admin/blocks", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_blocks():
    conn = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()

        if name:
            try:
                conn.execute(
                    "INSERT INTO blocks(name,description) VALUES(?,?)",
                    (name, description)
                )
                conn.commit()
                flash("Block added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("This block already exists.", "error")

        conn.close()
        return redirect(url_for("admin_blocks"))

    blocks = conn.execute(
        "SELECT * FROM blocks ORDER BY name"
    ).fetchall()

    conn.close()

    return render_template_string("""
    <h2>Manage College Blocks</h2>
    <form method="POST">
        <input name="name" placeholder="Block Name (A, B, C...)" required>
        <input name="description" placeholder="Description">
        <button>Add Block</button>
    </form>
    {% for b in blocks %}
        <p>{{ b.name }} - {{ b.description or '' }}
        <form method="POST" action="{{ url_for('delete_block',block_id=b.id) }}">
            <button>Delete</button>
        </form></p>
    {% endfor %}
    <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, blocks=blocks)


@app.route("/admin/blocks/delete/<int:block_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_block(block_id):
    conn = get_db()

    used = conn.execute(
        "SELECT COUNT(*) FROM timetable WHERE block_id=?",
        (block_id,)
    ).fetchone()[0]

    if used:
        flash("This block is being used in a timetable.", "error")
    else:
        conn.execute("UPDATE rooms SET block_id=NULL WHERE block_id=?", (block_id,))
        conn.execute("DELETE FROM blocks WHERE id=?", (block_id,))
        conn.commit()
        flash("Block deleted.", "success")

    conn.close()
    return redirect(url_for("admin_blocks"))


# ============================================================
# ADMIN: COURSES
# ============================================================

@app.route("/admin/courses", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_courses():
    conn = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip()
        duration = request.form.get("duration", "").strip()
        department = request.form.get("department", "").strip()

        if name:
            try:
                conn.execute("""
                    INSERT INTO courses(name,code,duration,department)
                    VALUES(?,?,?,?)
                """, (name, code, duration, department))
                conn.commit()
                flash("Course added.", "success")
            except sqlite3.IntegrityError:
                flash("Course already exists.", "error")

        conn.close()
        return redirect(url_for("admin_courses"))

    courses = conn.execute(
        "SELECT * FROM courses ORDER BY name"
    ).fetchall()
    conn.close()

    return render_template_string("""
    <h2>Manage Courses</h2>
    <form method="POST">
        <input name="name" placeholder="Course Name (B.Tech Data Science)" required>
        <input name="code" placeholder="Course Code">
        <input name="duration" placeholder="Duration">
        <input name="department" placeholder="Department">
        <button>Add Course</button>
    </form>
    {% for c in courses %}
        <p>{{ c.name }} | {{ c.code or '-' }} | {{ c.duration or '-' }}
        <form method="POST" action="{{ url_for('delete_course',course_id=c.id) }}">
            <button>Delete</button>
        </form></p>
    {% endfor %}
    <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, courses=courses)


@app.route("/admin/courses/delete/<int:course_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_course(course_id):
    conn = get_db()

    used = conn.execute(
        "SELECT COUNT(*) FROM timetable WHERE course_id=?",
        (course_id,)
    ).fetchone()[0]

    if used:
        flash("This course is being used in a timetable.", "error")
    else:
        conn.execute("DELETE FROM subjects WHERE course_id=?", (course_id,))
        conn.execute("UPDATE rooms SET course_id=NULL WHERE course_id=?", (course_id,))
        conn.execute("DELETE FROM courses WHERE id=?", (course_id,))
        conn.commit()
        flash("Course deleted.", "success")

    conn.close()
    return redirect(url_for("admin_courses"))


# ============================================================
# ADMIN: ROOMS
# ============================================================

@app.route("/admin/rooms", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_rooms():
    conn = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        room_type = request.form.get("room_type", "Classroom").strip()
        capacity = request.form.get("capacity", 60, type=int)
        block_id = request.form.get("block_id", type=int)
        course_id = request.form.get("course_id", type=int)

        if name:
            try:
                conn.execute("""
                    INSERT INTO rooms(name,room_type,capacity,block_id,course_id)
                    VALUES(?,?,?,?,?)
                """, (
                    name, room_type, capacity or 60,
                    block_id, course_id
                ))
                conn.commit()
                flash("Room added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("This room already exists in this block.", "error")

        conn.close()
        return redirect(url_for("admin_rooms"))

    rooms = conn.execute("""
        SELECT r.*,b.name AS block_name,c.name AS course_name
        FROM rooms r
        LEFT JOIN blocks b ON r.block_id=b.id
        LEFT JOIN courses c ON r.course_id=c.id
        ORDER BY b.name,r.name
    """).fetchall()

    blocks = conn.execute(
        "SELECT * FROM blocks ORDER BY name"
    ).fetchall()

    courses = conn.execute(
        "SELECT * FROM courses ORDER BY name"
    ).fetchall()

    room_types = conn.execute(
        "SELECT * FROM room_types ORDER BY name"
    ).fetchall()

    conn.close()

    return render_template_string("""
    <h2>Manage Rooms</h2>
    <form method="POST">
        <input name="name" placeholder="Room Number / Name" required>
        <select name="room_type">
            {% for t in room_types %}
                <option value="{{ t.name }}">{{ t.name }}</option>
            {% endfor %}
        </select>
        <input type="number" name="capacity" placeholder="Capacity" value="60">
        <select name="block_id">
            <option value="">Select Block</option>
            {% for b in blocks %}
                <option value="{{ b.id }}">{{ b.name }}</option>
            {% endfor %}
        </select>
        <select name="course_id">
            <option value="">All Courses</option>
            {% for c in courses %}
                <option value="{{ c.id }}">{{ c.name }}</option>
            {% endfor %}
        </select>
        <button>Add Room</button>
    </form>
    <h3>All Rooms</h3>
    {% for r in rooms %}
        <p>{{ r.name }} | {{ r.room_type }} | {{ r.block_name or '-' }}
        | Capacity: {{ r.capacity }}
        <form method="POST" action="{{ url_for('delete_room',room_id=r.id) }}">
            <button>Delete</button>
        </form></p>
    {% endfor %}
    <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, rooms=rooms, blocks=blocks, courses=courses, room_types=room_types)


@app.route("/admin/rooms/delete/<int:room_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_room(room_id):
    conn = get_db()

    used = conn.execute(
        "SELECT COUNT(*) FROM timetable WHERE room_id=?",
        (room_id,)
    ).fetchone()[0]

    if used:
        flash("This room is used in a timetable. Remove its timetable entries first.", "error")
    else:
        conn.execute("DELETE FROM rooms WHERE id=?", (room_id,))
        conn.commit()
        flash("Room deleted.", "success")

    conn.close()
    return redirect(url_for("admin_rooms"))


# ============================================================
# ADMIN: TIMETABLE
# ============================================================

@app.route("/admin/timetable", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_timetable():

    if request.method == "POST":
        action = request.form.get("action", "add")

        # Add academic year directly from timetable page
        if action == "add_year":
            year = request.form.get("year", "").strip()

            if year:
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO academic_years(year) VALUES(?)",
                        (year,)
                    )
                    conn.commit()
                    flash("Academic year added.", "success")
                except sqlite3.IntegrityError:
                    flash("Academic year already exists.", "error")
                finally:
                    conn.close()

            return redirect(url_for("admin_timetable"))

        # Add subject directly from timetable page
        if action == "add_subject":
            subject_name = request.form.get("subject_name", "").strip()
            subject_code = request.form.get("subject_code", "").strip()
            subject_semester = request.form.get("subject_semester", "").strip()
            course_id = request.form.get("course_id", type=int)

            if subject_name:
                conn = get_db()
                conn.execute("""
                    INSERT INTO subjects(name,code,semester,course_id)
                    VALUES(?,?,?,?)
                """, (
                    subject_name, subject_code,
                    subject_semester, course_id
                ))
                conn.commit()
                conn.close()
                flash("Subject added.", "success")

            return redirect(url_for("admin_timetable"))

        # Add faculty directly from timetable page
        if action == "add_faculty":
            name = request.form.get("faculty_name", "").strip()
            username = request.form.get("faculty_username", "").strip()
            email = request.form.get("faculty_email", "").strip().lower()
            password = request.form.get("faculty_password", "")

            if name and username and email and len(password) >= 8:
                conn = get_db()
                try:
                    conn.execute("""
                        INSERT INTO users(name,username,email,password,role)
                        VALUES(?,?,?,?, 'faculty')
                    """, (
                        name, username, email,
                        generate_password_hash(password)
                    ))
                    conn.commit()
                    flash("Faculty added successfully.", "success")
                except sqlite3.IntegrityError:
                    flash("Username or email already exists.", "error")
                finally:
                    conn.close()
            else:
                flash("Enter all faculty details. Password must be 8 characters.", "error")

            return redirect(url_for("admin_timetable"))

        # Add block directly from timetable page
        if action == "add_block":
            block_name = request.form.get("block_name", "").strip()

            if block_name:
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO blocks(name) VALUES(?)",
                        (block_name,)
                    )
                    conn.commit()
                    flash("Block added.", "success")
                except sqlite3.IntegrityError:
                    flash("Block already exists.", "error")
                finally:
                    conn.close()

            return redirect(url_for("admin_timetable"))

        # Add course directly from timetable page
        if action == "add_course":
            course_name = request.form.get("course_name", "").strip()

            if course_name:
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO courses(name) VALUES(?)",
                        (course_name,)
                    )
                    conn.commit()
                    flash("Course added.", "success")
                except sqlite3.IntegrityError:
                    flash("Course already exists.", "error")
                finally:
                    conn.close()

            return redirect(url_for("admin_timetable"))

        # Add room directly from timetable page
        if action == "add_room":
            room_name = request.form.get("room_name", "").strip()
            room_type = request.form.get("room_type", "Classroom").strip()
            block_id = request.form.get("block_id", type=int)
            capacity = request.form.get("capacity", 60, type=int)

            if room_name:
                conn = get_db()
                try:
                    conn.execute("""
                        INSERT INTO rooms(name,room_type,block_id,capacity)
                        VALUES(?,?,?,?)
                    """, (
                        room_name, room_type,
                        block_id, capacity or 60
                    ))
                    conn.commit()
                    flash("Room added.", "success")
                except sqlite3.IntegrityError:
                    flash("Room already exists in this block.", "error")
                finally:
                    conn.close()

            return redirect(url_for("admin_timetable"))

        # Delete timetable entry
        if action == "delete":
            entry_id = request.form.get("entry_id", type=int)

            conn = get_db()
            conn.execute("DELETE FROM timetable WHERE id=?", (entry_id,))
            conn.commit()
            conn.close()

            flash("Timetable entry deleted.", "success")
            return redirect(url_for("admin_timetable"))

        # Create timetable entry
        day = request.form.get("day", "").strip()
        time_slot = request.form.get("time_slot", "").strip()
        subject_id = request.form.get("subject_id", type=int)
        faculty_id = request.form.get("faculty_id", type=int)
        room_id = request.form.get("room_id", type=int)
        academic_year = request.form.get("academic_year", "").strip()
        date = request.form.get("date", "").strip()
        block_id = request.form.get("block_id", type=int)
        course_id = request.form.get("course_id", type=int)
        semester = request.form.get("semester", "").strip()
        status = request.form.get("status", "Scheduled").strip()

        if day not in DAYS or time_slot not in TIME_SLOTS:
            flash("Select a valid day and time slot.", "error")
            return redirect(url_for("admin_timetable"))

        if status not in ("Scheduled", "Free", "Break"):
            flash("Invalid timetable status.", "error")
            return redirect(url_for("admin_timetable"))

        if not academic_year:
            flash("Select an academic year.", "error")
            return redirect(url_for("admin_timetable"))

        if status == "Scheduled":
            if not all([subject_id, faculty_id, room_id, course_id, semester]):
                flash("Select subject, faculty, room, course and semester.", "error")
                return redirect(url_for("admin_timetable"))

            conflicts = get_conflict(
                day, time_slot, academic_year, date,
                faculty_id, room_id, course_id, semester
            )

            if conflicts:
                for message in conflicts:
                    flash(message, "error")
                return redirect(url_for("admin_timetable"))

        conn = get_db()
        conn.execute("""
            INSERT INTO timetable
            (day,time_slot,subject_id,faculty_id,room_id,
             academic_year,date,block_id,course_id,semester,status)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
        """, (
            day, time_slot,
            subject_id if status == "Scheduled" else None,
            faculty_id if status == "Scheduled" else None,
            room_id if status == "Scheduled" else None,
            academic_year, date, block_id, course_id,
            semester, status
        ))

        conn.commit()
        conn.close()

        flash("Timetable entry created successfully.", "success")
        return redirect(url_for("admin_timetable"))

    data = get_dropdown_data()
    timetable = get_timetable_query()

    return render_template(
        "admin_timetable.html",
        data=data,
        timetable=timetable,
        days=DAYS,
        time_slots=TIME_SLOTS,
        name=session.get("name")
    )


# ============================================================
# ADMIN: REPORTS
# ============================================================

@app.route("/admin/reports")
@login_required
@role_required("admin")
def admin_reports():
    conn = get_db()

    reports = {
        "students": conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='student'"
        ).fetchone()[0],

        "faculty": conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='faculty'"
        ).fetchone()[0],

        "subjects": conn.execute(
            "SELECT COUNT(*) FROM subjects"
        ).fetchone()[0],

        "rooms": conn.execute(
            "SELECT COUNT(*) FROM rooms"
        ).fetchone()[0],

        "lectures": conn.execute(
            "SELECT COUNT(*) FROM timetable WHERE status='Scheduled'"
        ).fetchone()[0]
    }

    conn.close()

    return render_template_string("""
        <h2>System Reports</h2>
        {% for key,value in reports.items() %}
            <p><b>{{ key|title }}:</b> {{ value }}</p>
        {% endfor %}
        <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, reports=reports)


# ============================================================
# ADMIN: SUPPORT REQUESTS
# ============================================================

@app.route("/admin/requests", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_requests():
    conn = get_db()

    if request.method == "POST":
        request_id = request.form.get("request_id", type=int)
        status = request.form.get("status", "Pending")

        if status in ("Pending", "Resolved", "Rejected"):
            conn.execute(
                "UPDATE support_requests SET status=? WHERE id=?",
                (status, request_id)
            )
            conn.commit()

        conn.close()
        return redirect(url_for("admin_requests"))

    requests_data = conn.execute(
        "SELECT * FROM support_requests ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template_string("""
        <h2>Help Requests</h2>
        {% for r in requests_data %}
            <div style="padding:15px;border:1px solid #ddd;margin:10px">
                <b>{{ r.subject }}</b>
                <p>{{ r.name }} | {{ r.email }}</p>
                <p>{{ r.message }}</p>
                <p>Status: {{ r.status }}</p>
                <form method="POST">
                    <input type="hidden" name="request_id" value="{{ r.id }}">
                    <select name="status">
                        <option>Pending</option>
                        <option>Resolved</option>
                        <option>Rejected</option>
                    </select>
                    <button>Update</button>
                </form>
            </div>
        {% endfor %}
        <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, requests_data=requests_data)


# ============================================================
# ADMIN: SETTINGS
# ============================================================

@app.route("/admin/settings", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_settings():
    conn = get_db()

    if request.method == "POST":
        college = request.form.get("college_name", "").strip()
        system = request.form.get("system_name", "").strip()
        year = request.form.get("academic_year", "").strip()

        for key, value in {
            "college_name": college,
            "system_name": system,
            "academic_year": year
        }.items():
            conn.execute("""
                INSERT INTO system_settings(setting_key,setting_value)
                VALUES(?,?)
                ON CONFLICT(setting_key)
                DO UPDATE SET setting_value=excluded.setting_value
            """, (key, value))

        if year:
            conn.execute("""
                INSERT OR IGNORE INTO academic_years(year)
                VALUES(?)
            """, (year,))

        conn.commit()
        flash("Settings updated.", "success")

    settings = {
        "college_name": setting("college_name"),
        "system_name": setting("system_name"),
        "academic_year": setting("academic_year")
    }

    conn.close()

    return render_template_string("""
        <h2>System Settings</h2>
        <form method="POST">
            <label>College Name</label><br>
            <input name="college_name" value="{{ settings.college_name }}"><br>
            <label>System Name</label><br>
            <input name="system_name" value="{{ settings.system_name }}"><br>
            <label>Academic Year</label><br>
            <input name="academic_year" value="{{ settings.academic_year }}"><br>
            <button>Save Settings</button>
        </form>
        <a href="{{ url_for('admin_dashboard') }}">Dashboard</a>
    """, settings=settings)


# ============================================================
# FACULTY DASHBOARD
# ============================================================

@app.route("/faculty")
@app.route("/faculty/dashboard")
@login_required
@role_required("faculty")
def faculty_dashboard():
    faculty_id = session["user_id"]

    timetable = get_timetable_query(
        "t.faculty_id=?",
        (faculty_id,)
    )

    conn = get_db()

    subjects = conn.execute("""
        SELECT DISTINCT s.*
        FROM subjects s
        JOIN timetable t ON t.subject_id=s.id
        WHERE t.faculty_id=?
        ORDER BY s.name
    """, (faculty_id,)).fetchall()

    teaching_hours = len([
        x for x in timetable if x["status"] == "Scheduled"
    ])

    students = conn.execute("""
        SELECT DISTINCT u.*
        FROM users u
        JOIN timetable t
        ON u.course=(
            SELECT c.name FROM courses c WHERE c.id=t.course_id
        )
        AND u.semester=t.semester
        WHERE t.faculty_id=? AND u.role='student'
        ORDER BY u.name
    """, (faculty_id,)).fetchall()

    leaves = conn.execute("""
        SELECT * FROM leave_requests
        WHERE faculty_id=?
        ORDER BY id DESC
    """, (faculty_id,)).fetchall()

    assignments = conn.execute("""
        SELECT a.*,s.name AS subject_name
        FROM assignments a
        LEFT JOIN subjects s ON a.subject_id=s.id
        WHERE a.faculty_id=?
        ORDER BY a.id DESC
    """, (faculty_id,)).fetchall()

    conn.close()

    return render_template(
        "faculty_dashboard.html",
        timetable=timetable,
        subjects=subjects,
        students=students,
        leaves=leaves,
        assignments=assignments,
        teaching_hours=teaching_hours,
        name=session.get("name"),
        days=DAYS,
        time_slots=TIME_SLOTS
    )


# ============================================================
# FACULTY: ATTENDANCE
# ============================================================

@app.route("/faculty/attendance", methods=["GET", "POST"])
@login_required
@role_required("faculty")
def faculty_attendance():
    faculty_id = session["user_id"]
    conn = get_db()

    if request.method == "POST":
        student_id = request.form.get("student_id", type=int)
        subject_id = request.form.get("subject_id", type=int)
        status = request.form.get("status", "Present")
        attendance_date = request.form.get(
            "attendance_date", datetime.now().strftime("%Y-%m-%d")
        )

        if status not in ("Present", "Absent", "Late"):
            status = "Present"

        # Ensure this faculty teaches the selected subject
        allowed = conn.execute("""
            SELECT id FROM timetable
            WHERE faculty_id=? AND subject_id=?
            LIMIT 1
        """, (faculty_id, subject_id)).fetchone()

        if allowed and student_id:
            conn.execute("""
                INSERT INTO attendance
                (student_id,subject_id,attendance_date,status,marked_by)
                VALUES(?,?,?,?,?)
            """, (
                student_id, subject_id,
                attendance_date, status, faculty_id
            ))
            conn.commit()
            flash("Attendance marked.", "success")
        else:
            flash("You cannot mark attendance for this subject.", "error")

    students = conn.execute("""
        SELECT * FROM users WHERE role='student' ORDER BY name
    """).fetchall()

    subjects = conn.execute("""
        SELECT DISTINCT s.*
        FROM subjects s
        JOIN timetable t ON t.subject_id=s.id
        WHERE t.faculty_id=?
    """, (faculty_id,)).fetchall()

    records = conn.execute("""
        SELECT a.*,u.name AS student_name,s.name AS subject_name
        FROM attendance a
        JOIN users u ON a.student_id=u.id
        LEFT JOIN subjects s ON a.subject_id=s.id
        WHERE a.marked_by=?
        ORDER BY a.attendance_date DESC
    """, (faculty_id,)).fetchall()

    conn.close()

    return render_template_string("""
        <h2>Attendance Management</h2>
        <form method="POST">
            <select name="student_id" required>
                <option value="">Select Student</option>
                {% for s in students %}
                    <option value="{{ s.id }}">{{ s.name }}</option>
                {% endfor %}
            </select>
            <select name="subject_id" required>
                <option value="">Select Subject</option>
                {% for s in subjects %}
                    <option value="{{ s.id }}">{{ s.name }}</option>
                {% endfor %}
            </select>
            <input type="date" name="attendance_date" required>
            <select name="status">
                <option>Present</option>
                <option>Absent</option>
                <option>Late</option>
            </select>
            <button>Mark Attendance</button>
        </form>
        <h3>Attendance Records</h3>
        {% for r in records %}
            <p>{{ r.student_name }} | {{ r.subject_name }} |
            {{ r.attendance_date }} | {{ r.status }}</p>
        {% endfor %}
        <a href="{{ url_for('faculty_dashboard') }}">Dashboard</a>
    """, students=students, subjects=subjects, records=records)


# ============================================================
# FACULTY: LEAVE REQUESTS
# ============================================================

@app.route("/faculty/leave", methods=["GET", "POST"])
@login_required
@role_required("faculty")
def faculty_leave():
    faculty_id = session["user_id"]
    conn = get_db()

    if request.method == "POST":
        leave_date = request.form.get("leave_date", "")
        reason = request.form.get("reason", "").strip()

        if leave_date and reason:
            conn.execute("""
                INSERT INTO leave_requests(faculty_id,leave_date,reason)
                VALUES(?,?,?)
            """, (faculty_id, leave_date, reason))
            conn.commit()
            flash("Leave request submitted.", "success")

    leaves = conn.execute("""
        SELECT * FROM leave_requests
        WHERE faculty_id=?
        ORDER BY id DESC
    """, (faculty_id,)).fetchall()

    conn.close()

    return render_template_string("""
        <h2>Leave Requests</h2>
        <form method="POST">
            <input type="date" name="leave_date" required>
            <textarea name="reason" placeholder="Reason for leave" required></textarea>
            <button>Submit Request</button>
        </form>
        {% for l in leaves %}
            <p>{{ l.leave_date }} | {{ l.reason }} | {{ l.status }}</p>
        {% endfor %}
        <a href="{{ url_for('faculty_dashboard') }}">Dashboard</a>
    """, leaves=leaves)


# ============================================================
# STUDENT DASHBOARD
# ============================================================

@app.route("/student")
@app.route("/student/dashboard")
@login_required
@role_required("student")
def student_dashboard():
    student_id = session["user_id"]

    conn = get_db()
    student = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (student_id,)
    ).fetchone()

    course_name = student["course"] or ""
    semester = student["semester"] or ""

    course = conn.execute(
        "SELECT id FROM courses WHERE name=?",
        (course_name,)
    ).fetchone()

    course_id = course["id"] if course else None

    if course_id:
        timetable = get_timetable_query(
            """
            t.course_id=?
            AND COALESCE(t.semester,'')=?
            """,
            (course_id, semester)
        )
    else:
        timetable = []

    subjects = conn.execute("""
        SELECT * FROM subjects
        WHERE (course_id=? OR course_id IS NULL)
        AND (semester=? OR semester IS NULL OR semester='')
        ORDER BY name
    """, (course_id, semester)).fetchall()

    attendance = conn.execute("""
        SELECT a.*,s.name AS subject_name
        FROM attendance a
        LEFT JOIN subjects s ON a.subject_id=s.id
        WHERE a.student_id=?
        ORDER BY a.attendance_date DESC
    """, (student_id,)).fetchall()

    total_attendance = len(attendance)
    present_count = len([
        a for a in attendance if a["status"] == "Present"
    ])

    attendance_percentage = (
        round((present_count / total_attendance) * 100, 1)
        if total_attendance else 0
    )

    notices = conn.execute("""
        SELECT * FROM notices
        WHERE audience='All'
        OR audience='Students'
        OR (course_id=? AND course_id IS NOT NULL)
        ORDER BY id DESC
    """, (course_id,)).fetchall()

    assignments = conn.execute("""
        SELECT a.*,s.name AS subject_name
        FROM assignments a
        LEFT JOIN subjects s ON a.subject_id=s.id
        WHERE (a.course_id=? OR a.course_id IS NULL)
        AND (a.semester=? OR a.semester IS NULL OR a.semester='')
        ORDER BY a.due_date
    """, (course_id, semester)).fetchall()

    conn.close()

    return render_template(
        "student_dashboard.html",
        student=student,
        timetable=timetable,
        subjects=subjects,
        attendance=attendance,
        attendance_percentage=attendance_percentage,
        total_attendance=total_attendance,
        notices=notices,
        assignments=assignments,
        name=student["name"],
        days=DAYS,
        time_slots=TIME_SLOTS
    )


# ============================================================
# STUDENT: PROFILE UPDATE
# ============================================================

@app.route("/student/profile", methods=["POST"])
@login_required
@role_required("student")
def student_profile():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()

    if name:
        conn = get_db()
        conn.execute(
            "UPDATE users SET name=?,phone=? WHERE id=?",
            (name, phone, session["user_id"])
        )
        conn.commit()
        conn.close()

        session["name"] = name
        flash("Profile updated.", "success")

    return redirect(url_for("student_dashboard"))


# ============================================================
# FACULTY: PROFILE UPDATE
# ============================================================

@app.route("/faculty/profile", methods=["POST"])
@login_required
@role_required("faculty")
def faculty_profile():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()

    if name:
        conn = get_db()
        conn.execute(
            "UPDATE users SET name=?,phone=? WHERE id=?",
            (name, phone, session["user_id"])
        )
        conn.commit()
        conn.close()

        session["name"] = name
        flash("Profile updated.", "success")

    return redirect(url_for("faculty_dashboard"))


# ============================================================
# CHANGE PASSWORD
# ============================================================

@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form.get("old_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE id=?",
            (session["user_id"],)
        ).fetchone()

        if not check_password_hash(user["password"], old_password):
            flash("Current password is incorrect.", "error")
        elif len(new_password) < 8:
            flash("New password must contain at least 8 characters.", "error")
        elif new_password != confirm_password:
            flash("New passwords do not match.", "error")
        else:
            conn.execute(
                "UPDATE users SET password=? WHERE id=?",
                (generate_password_hash(new_password), session["user_id"])
            )
            conn.commit()
            flash("Password changed successfully.", "success")

        conn.close()

    return render_template_string("""
        <h2>Change Password</h2>
        {% with messages=get_flashed_messages(with_categories=true) %}
            {% for category,message in messages %}
                <p>{{ message }}</p>
            {% endfor %}
        {% endwith %}
        <form method="POST">
            <input type="password" name="old_password" placeholder="Current Password" required>
            <input type="password" name="new_password" placeholder="New Password" required>
            <input type="password" name="confirm_password" placeholder="Confirm New Password" required>
            <button>Update Password</button>
        </form>
        <a href="{{ url_for('home') }}">Back to Dashboard</a>
    """)


# ============================================================
# ERROR PAGES
# ============================================================

@app.errorhandler(403)
def forbidden(error):
    return render_template_string("""
        <h2>403 - Access Denied</h2>
        <p>You do not have permission to open this page.</p>
        <a href="{{ url_for('home') }}">Go to Dashboard</a>
    """), 403


@app.errorhandler(404)
def not_found(error):
    return render_template_string("""
        <h2>404 - Page Not Found</h2>
        <a href="{{ url_for('home') }}">Go to Dashboard</a>
    """), 404


# ============================================================
# START APPLICATION
# ============================================================

if __name__ == "__main__":
    init_db()
    print("=" * 55)
    print("SMART FACULTY & ACADEMIC TIMETABLE MANAGEMENT SYSTEM")
    print("Database:", DB_PATH)
    print("Open: http://127.0.0.1:5000")
    print("=" * 55)

    app.run(debug=True)
