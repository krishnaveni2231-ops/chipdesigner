"""
ChipDesign — Secure Flask Server
Zero JS file exposure. All code delivered inline, per-session, behind auth.
"""
import os
import hashlib
import secrets
import sqlite3
import json
from datetime import datetime
from functools import wraps
from flask import Flask, request, session, redirect, url_for, send_from_directory, Response, jsonify

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRIVATE_DIR = os.path.join(BASE_DIR, "private")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
DB_PATH = os.path.join(BASE_DIR, "chipdesign.db")

app = Flask(__name__, static_folder=PUBLIC_DIR, static_url_path="/static")
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# ─── Database ────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS designs (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            name TEXT DEFAULT 'New Design',
            nodes TEXT DEFAULT '[]',
            edges TEXT DEFAULT '[]',
            parameters TEXT DEFAULT '[]',
            custom_code_map TEXT DEFAULT '{}',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)
    # Create default admin user if not exists
    existing = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if not existing:
        pw_hash = hashlib.sha256("chipdesign2026".encode()).hexdigest()
        conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", ("admin", pw_hash))
        conn.commit()
    conn.close()

init_db()

# ─── Auth ────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        pw_hash = hashlib.sha256(password.encode()).hexdigest()
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ? AND password_hash = ?", (username, pw_hash)).fetchone()
        conn.close()
        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["watermark"] = secrets.token_hex(8)
            return redirect("/")
        return login_page(error="Invalid username or password")
    return login_page()

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

def login_page(error=None):
    error_html = f'<div class="error">{error}</div>' if error else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ChipDesign — Login</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            background: #0f172a;
            color: #e2e8f0;
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .login-card {{
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 16px;
            padding: 40px;
            width: 380px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.5);
        }}
        .logo {{
            text-align: center;
            margin-bottom: 30px;
        }}
        .logo img {{ height: 40px; }}
        .logo h1 {{
            font-size: 24px;
            color: #10b981;
            margin-top: 12px;
            font-weight: 700;
        }}
        .logo p {{
            color: #64748b;
            font-size: 13px;
            margin-top: 4px;
        }}
        input {{
            width: 100%;
            padding: 12px 16px;
            border: 1px solid #334155;
            border-radius: 8px;
            background: #0f172a;
            color: #e2e8f0;
            font-size: 14px;
            margin-bottom: 16px;
            outline: none;
            transition: border-color 0.2s;
        }}
        input:focus {{ border-color: #10b981; }}
        button {{
            width: 100%;
            padding: 12px;
            background: linear-gradient(135deg, #10b981, #059669);
            color: #fff;
            border: none;
            border-radius: 8px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
            transition: transform 0.1s, box-shadow 0.2s;
        }}
        button:hover {{
            transform: translateY(-1px);
            box-shadow: 0 6px 20px rgba(16, 185, 129, 0.3);
        }}
        .error {{
            background: #451a2a;
            color: #f87171;
            padding: 10px 14px;
            border-radius: 8px;
            font-size: 13px;
            margin-bottom: 16px;
            border: 1px solid #7f1d1d;
        }}
        label {{
            font-size: 12px;
            color: #94a3b8;
            display: block;
            margin-bottom: 6px;
            font-weight: 500;
        }}
    </style>
</head>
<body>
    <div class="login-card">
        <div class="logo">
            <h1>⬡ ChipDesign</h1>
            <p>SoC Architecture Platform</p>
        </div>
        {error_html}
        <form method="POST" action="/login">
            <label>Username</label>
            <input type="text" name="username" placeholder="Enter username" required autofocus>
            <label>Password</label>
            <input type="password" name="password" placeholder="Enter password" required>
            <button type="submit">Sign In</button>
        </form>
    </div>
</body>
</html>"""

# ─── Anti-Debug Script ───────────────────────────────────────────────────

ANTI_DEBUG_SCRIPT = """
<script>
(function(){
    // Block right-click
    document.addEventListener('contextmenu', function(e){ e.preventDefault(); });
    // Block DevTools shortcuts
    document.addEventListener('keydown', function(e){
        if(e.key==='F12') { e.preventDefault(); return false; }
        if(e.ctrlKey && e.shiftKey && (e.key==='I'||e.key==='J'||e.key==='C')) { e.preventDefault(); return false; }
        if(e.ctrlKey && e.key==='u') { e.preventDefault(); return false; }
    });
    // Detect DevTools via debugger timing
    var _t = setInterval(function(){
        var s = performance.now();
        debugger;
        if(performance.now() - s > 100){
            document.body.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100vh;background:#0f172a;color:#ef4444;font-size:24px;font-family:sans-serif">Access Denied</div>';
            clearInterval(_t);
        }
    }, 3000);
})();
</script>
"""

# ─── Secure App Delivery ─────────────────────────────────────────────────

@app.route("/")
@login_required
def index():
    return serve_app()

@app.route("/dashboard")
@login_required
def dashboard():
    return serve_app()

@app.route("/design/<design_id>")
@login_required
def design(design_id):
    return serve_app()

@app.route("/plans")
@login_required
def plans():
    return serve_app()

@app.route("/contact_sales")
@login_required
def contact_sales():
    return serve_app()

@app.route("/enterprise")
@login_required
def enterprise():
    return serve_app()

def serve_app():
    """Read JS/CSS from /private/, inline into HTML, never expose files."""
    watermark = session.get("watermark", "none")

    # Read private files
    with open(os.path.join(PRIVATE_DIR, "main.css"), "r", encoding="utf-8") as f:
        css_content = f.read()
    with open(os.path.join(PRIVATE_DIR, "bypass.js"), "r", encoding="utf-8") as f:
        bypass_content = f.read()
    with open(os.path.join(PRIVATE_DIR, "main.js"), "r", encoding="utf-8") as f:
        main_content = f.read()

    # Inject watermark as a hidden variable
    watermark_code = f"var __wm='{watermark}';"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ChipDesign — SoC Architecture Platform</title>
    <style>{css_content}</style>
</head>
<body>
    <div id="root"></div>
    {ANTI_DEBUG_SCRIPT}
    <script>{watermark_code}{bypass_content}</script>
    <script type="module">{main_content}</script>
</body>
</html>"""

    response = Response(html, mimetype="text/html")
    # Security headers — prevent caching, framing, sniffing
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = "script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'"
    return response

# ─── Block direct access to JS/CSS files ─────────────────────────────────

@app.route("/main.js")
@app.route("/bypass.js")
@app.route("/main.css")
@app.route("/private/<path:filename>")
def block_direct_access(filename=None):
    return Response("404 Not Found", status=404, mimetype="text/plain")

# ─── Design CRUD API ─────────────────────────────────────────────────────

@app.route("/api/designs", methods=["GET"])
@login_required
def list_designs():
    conn = get_db()
    designs = conn.execute("SELECT * FROM designs WHERE user_id = ? ORDER BY updated_at DESC",
                          (session["user_id"],)).fetchall()
    conn.close()
    return jsonify([dict(d) for d in designs])

@app.route("/api/designs", methods=["POST"])
@login_required
def create_design():
    data = request.json
    design_id = data.get("id", secrets.token_hex(16))
    conn = get_db()
    conn.execute("INSERT INTO designs (id, user_id, name) VALUES (?, ?, ?)",
                (design_id, session["user_id"], data.get("name", "New Design")))
    conn.commit()
    design = conn.execute("SELECT * FROM designs WHERE id = ?", (design_id,)).fetchone()
    conn.close()
    return jsonify(dict(design))

@app.route("/api/designs/<design_id>", methods=["PUT"])
@login_required
def update_design(design_id):
    data = request.json
    conn = get_db()
    conn.execute("""UPDATE designs SET name=?, nodes=?, edges=?, parameters=?,
                    custom_code_map=?, updated_at=? WHERE id=? AND user_id=?""",
                (data.get("name", "New Design"),
                 json.dumps(data.get("nodes", [])),
                 json.dumps(data.get("edges", [])),
                 json.dumps(data.get("parameters", [])),
                 json.dumps(data.get("custom_code_map", {})),
                 datetime.now().isoformat(),
                 design_id, session["user_id"]))
    conn.commit()
    conn.close()
    return jsonify({"success": True})

@app.route("/api/designs/<design_id>", methods=["DELETE"])
@login_required
def delete_design(design_id):
    conn = get_db()
    conn.execute("DELETE FROM designs WHERE id = ? AND user_id = ?", (design_id, session["user_id"]))
    conn.commit()
    conn.close()
    return jsonify({"success": True})

# ─── Static assets (only logo/favicon) ───────────────────────────────────

@app.route("/logo.png")
def serve_logo():
    return send_from_directory(PUBLIC_DIR, "logo.png")

# ─── Run ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    print("=" * 50)
    print("  ChipDesign Secure Server")
    print(f"  http://localhost:{port}")
    print("  Default login: admin / chipdesign2026")
    print("=" * 50)
    app.run(host="0.0.0.0", port=port, debug=False)
