import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, request, redirect, url_for, session, flash, render_template_string, g, Response
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(APP_DIR, "mustafa_football.db"))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "5M-FUTBOL-change-this-secret-key")

# -------------------- DATABASE --------------------

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def columns(table):
    return {r["name"] for r in db().execute(f"PRAGMA table_info({table})").fetchall()}

def add_column(table, name, definition):
    if name not in columns(table):
        db().execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT NOT NULL,
        number INTEGER DEFAULT 0,
        position TEXT DEFAULT 'Belirtilmedi',
        photo TEXT DEFAULT '',
        captain INTEGER DEFAULT 0,
        goals INTEGER DEFAULT 0,
        assists INTEGER DEFAULT 0,
        appearances INTEGER DEFAULT 0,
        rating REAL DEFAULT 0,
        active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS matches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opponent TEXT NOT NULL,
        match_date TEXT NOT NULL,
        venue TEXT DEFAULT '',
        our_score INTEGER,
        their_score INTEGER,
        status TEXT DEFAULT 'Planlandı',
        notes TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS trainings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        training_date TEXT NOT NULL,
        details TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        training_id INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        present INTEGER DEFAULT 0,
        UNIQUE(training_id, player_id),
        FOREIGN KEY(training_id) REFERENCES trainings(id) ON DELETE CASCADE,
        FOREIGN KEY(player_id) REFERENCES players(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        message TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS awards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        season TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(player_id) REFERENCES players(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS tactics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        formation TEXT DEFAULT '4-3-3',
        notes TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS transfer_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_name TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS polls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT NOT NULL,
        options TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    # Eski veritabanlarında players.active sütunu bulunmayabilir.
    # Mevcut oyuncu kayıtlarını silmeden eksik sütunu ekle.
    player_columns = {row[1] for row in conn.execute("PRAGMA table_info(players)").fetchall()}
    if "active" not in player_columns:
        conn.execute("ALTER TABLE players ADD COLUMN active INTEGER DEFAULT 1")
    conn.execute("UPDATE players SET active=1 WHERE active IS NULL")
    conn.commit()
    conn.close()

init_db()

# -------------------- HELPERS --------------------

def current_user():
    if not session.get("user_id"):
        return None
    return db().execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("login"))
        if user["role"] != "admin":
            flash("Bu işlem için yönetici yetkisi gerekiyor.", "error")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper

BASE = """
<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#08090c">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="5/M FUTBOL">
<link rel="manifest" href="{{ url_for('pwa_manifest') }}">
<link rel="icon" type="image/svg+xml" href="{{ url_for('pwa_icon') }}">
<link rel="apple-touch-icon" href="{{ url_for('pwa_icon') }}">
<title>{{ title }} | 5/M FUTBOL</title>
<style>
:root{--bg:#08090c;--panel:#12151b;--panel2:#191e27;--gold:#e4b84f;--gold2:#9d7626;--muted:#9ba3b1;--line:#282f3b;--red:#e35d5d;--green:#55c58a}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 50% -15%,#282114 0,#0b0d12 42%,var(--bg) 78%);color:#f5f6f8;font-family:Arial,Helvetica,sans-serif;min-height:100vh}
header{background:rgba(12,14,19,.96);backdrop-filter:blur(12px);border-bottom:1px solid #34303a;padding:14px 4%;display:flex;align-items:center;justify-content:space-between;gap:14px;position:sticky;top:0;z-index:5;box-shadow:0 8px 30px #0007}
.brand{font-weight:1000;letter-spacing:1.7px;color:var(--gold);font-size:21px;text-decoration:none;text-shadow:0 0 22px #d6ad3d33}
nav{display:flex;gap:7px;flex-wrap:wrap}nav a,.btn{color:#17130a;background:linear-gradient(135deg,#f1d17c,#c99b35);padding:10px 14px;border-radius:11px;text-decoration:none;font-weight:800;border:1px solid #f4d98e55;cursor:pointer;font-size:13px;box-shadow:0 5px 16px #0003;transition:.18s}
nav a:hover,.btn:hover{transform:translateY(-2px);filter:brightness(1.08)}nav a.secondary,.btn.secondary{background:#1b2029;color:#e8ebf1;border:1px solid #343c49;box-shadow:none}
main{max-width:1180px;margin:28px auto;padding:0 17px}.hero{position:relative;overflow:hidden;padding:30px;border:1px solid #665027;background:linear-gradient(115deg,#242016 0%,#15171d 58%,#11151d 100%);border-radius:23px;margin-bottom:20px;box-shadow:0 16px 38px #0005}.hero:after{content:'5/M';position:absolute;right:24px;bottom:-27px;font-size:100px;font-weight:1000;letter-spacing:-8px;color:#e4b84f0d;pointer-events:none}.hero h1{font-size:30px;letter-spacing:.2px;margin-bottom:8px}.hero p{max-width:650px;line-height:1.6}
h1,h2,h3{margin-top:0}h2{color:var(--gold);font-size:19px;letter-spacing:.3px}.muted{color:var(--muted)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:15px}
.card{position:relative;background:linear-gradient(145deg,#191e27,#11151c);border:1px solid #303846;border-radius:19px;padding:19px;margin-bottom:15px;box-shadow:0 10px 25px #0003}.stat{font-size:31px;font-weight:1000;color:var(--gold);margin-top:9px;letter-spacing:.5px}
form.stack{display:grid;gap:11px}input,select,textarea{width:100%;padding:13px;border-radius:11px;border:1px solid #394251;background:#0b0e13;color:#fff;font:inherit}input:focus,select:focus,textarea:focus{outline:2px solid #d6ad3d66;border-color:var(--gold)}textarea{min-height:90px;resize:vertical}label{font-size:13px;color:#c7ccd5}
button{font:inherit}.btn.danger{background:#512323;color:#fff}.btn.green{background:#174b35;color:#fff}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);font-size:14px}th{color:var(--gold);font-size:12px;text-transform:uppercase;letter-spacing:.7px}.table-wrap{overflow-x:auto}
.flash{padding:13px 15px;border-radius:12px;background:#2a2417;border:1px solid #80642b;margin-bottom:13px}.flash.error{background:#321b1b;border-color:#713333}.player{display:flex;align-items:center;gap:12px}.avatar{width:52px;height:52px;border-radius:15px;background:#292316;display:grid;place-items:center;color:var(--gold);font-weight:bold;overflow:hidden}.avatar img{width:100%;height:100%;object-fit:cover}
footer{text-align:center;color:#707987;padding:30px;font-size:12px}a{color:var(--gold)}.inline{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.inline form{display:inline}
/* Kutucuklu profesyonel ana menü */
.dashboard-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:18px 0 22px}.dash-tile{min-height:132px;display:flex;flex-direction:column;justify-content:space-between;padding:19px;border-radius:19px;text-decoration:none;color:#f7f7f7;background:linear-gradient(145deg,#1c222c,#11151c);border:1px solid #343d4b;box-shadow:0 12px 25px #0004;transition:.2s;position:relative;overflow:hidden}.dash-tile:after{content:attr(data-mark);position:absolute;right:12px;bottom:-18px;font-size:76px;font-weight:900;color:#e4b84f12}.dash-tile:hover{transform:translateY(-3px);border-color:#b38b3d;box-shadow:0 15px 30px #0006}.tile-icon{font-size:27px}.tile-title{font-size:16px;font-weight:900;letter-spacing:.2px}.tile-sub{font-size:12px;color:#aab2bf;margin-top:5px}.section-kicker{color:#9ba3b1;font-size:11px;font-weight:800;letter-spacing:1.7px;text-transform:uppercase;margin:23px 2px 10px}
@media(min-width:760px){.dashboard-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.dash-tile{min-height:155px;padding:22px}}
@media(max-width:650px){header{align-items:flex-start;flex-direction:column}nav{gap:6px}nav a{padding:8px 10px;font-size:12px}main{margin:17px auto}.hero{padding:22px}.hero h1{font-size:24px}.dashboard-grid{gap:10px}.dash-tile{min-height:125px;padding:15px}.tile-title{font-size:14px}th,td{padding:8px;font-size:12px}}
</style></head><body>
<header><a class="brand" href="{{ url_for('dashboard') }}">5/M FUTBOL</a>
<nav>
{% if user %}
<a href="{{ url_for('dashboard') }}">Ana Sayfa</a><a href="{{ url_for('players') }}" class="secondary">Kadro</a>
<a href="{{ url_for('matches') }}" class="secondary">Maçlar</a><a href="{{ url_for('stats') }}" class="secondary">İstatistik</a>
<a href="{{ url_for('announcements') }}" class="secondary">Duyurular</a><a href="{{ url_for('chat') }}" class="secondary">Sohbet</a>
{% if user.role == 'admin' %}<a href="{{ url_for('admin') }}">Yönetim</a>{% endif %}
<a href="{{ url_for('logout') }}" class="secondary">Çıkış</a>
{% endif %}
</nav></header><main>
{% with messages=get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="flash {{ 'error' if category=='error' else '' }}">{{ message }}</div>{% endfor %}{% endwith %}
{{ body|safe }}
</main><footer>5/M FUTBOL · Kulüp Yönetim Platformu</footer>
<script>if ('serviceWorker' in navigator) { window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(err => console.log('PWA kayıt hatası:', err))); }</script>
</body></html>
"""

def page(title, body, **kwargs):
    active_user = current_user()
    return render_template_string(BASE, title=title,
                                  body=render_template_string(body, user=active_user, **kwargs),
                                  user=active_user)

# -------------------- AUTH --------------------

@app.route("/")
def home():
    return redirect(url_for("dashboard") if current_user() else url_for("login"))

@app.route("/giris", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash("Giriş başarılı. Hoş geldin!")
            return redirect(url_for("dashboard"))
        flash("Kullanıcı adı veya şifre hatalı.", "error")
    return page("Giriş Yap", """
    <div class="auth-screen">
      <div class="auth-topline"><span>♛ 5/M FUTBOL</span><span>RESMÎ TAKIM PORTALI</span></div>
      <section class="auth-hero">
        <div class="auth-ball">⚽</div>
        <div class="auth-crest"><span>♛</span><b>5/M</b><small>FUTBOL</small><i>★</i></div>
        <div class="auth-team">5/M FUTBOL</div>
        <div class="auth-slogan">BİR TAKIM, BİR AİLE</div>
        <p>Birlikte mücadele et. Birlikte kazan.</p>
      </section>
      <section class="auth-box">
        <div class="auth-tabs"><a class="active" href="{{ url_for('login') }}">GİRİŞ YAP</a><a href="{{ url_for('register') }}">KAYIT OL</a></div>
        <h2>Takımına Hoş Geldin</h2><p class="auth-hint">Devam etmek için hesabına giriş yap.</p>
        <form class="auth-form" method="post">
          <label for="username">KULLANICI ADI</label><div class="auth-input"><span>♟</span><input id="username" name="username" placeholder="Kullanıcı adın" required autocomplete="username"></div>
          <label for="password">ŞİFRE</label><div class="auth-input"><span>🔒</span><input id="password" type="password" name="password" placeholder="Şifren" required autocomplete="current-password"><button type="button" class="show-pass" onclick="const p=document.getElementById('password');p.type=p.type==='password'?'text':'password'">◉</button></div>
          <button class="auth-submit" type="submit">GİRİŞ YAP <span>➜</span></button>
        </form>
        <div class="auth-foot">5/M FUTBOL <span>★</span> DAHA GÜÇLÜYÜZ BİRLİKTE</div>
      </section>
    </div>
    <style>
    body:has(.auth-screen)>header{display:none}body:has(.auth-screen)>footer{display:none}body:has(.auth-screen) main{max-width:620px;margin:0 auto;padding:0 13px 28px}
    .auth-screen{min-height:calc(100vh - 30px);color:#fff;padding-bottom:18px;background:radial-gradient(ellipse at 50% 12%,#6d4b1b55,transparent 35%),radial-gradient(ellipse at 50% 65%,#35240d44,transparent 60%)}
    .auth-topline{display:flex;justify-content:space-between;align-items:center;padding:15px 5px;color:#dcb653;font-size:10px;font-weight:900;letter-spacing:1.4px;border-bottom:1px solid #5c4724}
    .auth-hero{text-align:center;padding:24px 12px 22px;position:relative;overflow:hidden;background:radial-gradient(ellipse at 50% 45%,#8d621e33,transparent 65%)}
    .auth-ball{position:absolute;left:2%;top:26px;font-size:72px;opacity:.15;transform:rotate(-18deg)}
    .auth-crest{width:116px;height:133px;margin:0 auto 12px;border:3px solid #d9ae4e;border-radius:44% 44% 48% 48%;background:linear-gradient(145deg,#30230e,#08090c 68%);box-shadow:0 0 25px #d9ae4e55,inset 0 0 18px #d9ae4e22;display:flex;flex-direction:column;justify-content:center;align-items:center;color:#f4d17b;clip-path:polygon(0 0,100% 0,100% 76%,50% 100%,0 76%)}
    .auth-crest span{font-size:24px;line-height:23px}.auth-crest b{font-size:36px;line-height:39px;text-shadow:0 0 12px #e4b84f88}.auth-crest small{font-weight:900;letter-spacing:2px}.auth-crest i{font-style:normal;font-size:15px}
    .auth-team{font-size:clamp(27px,7vw,43px);font-weight:1000;letter-spacing:1px;color:#f3d17b;text-shadow:0 2px #75501a,0 0 20px #e4b84f66}.auth-slogan{font-size:14px;font-weight:900;letter-spacing:3px;color:#e8c36d;margin-top:5px}.auth-hero p{font-size:12px;color:#c6c0b4;margin:9px 0 0}
    .auth-box{max-width:480px;margin:0 auto;padding:20px 18px 16px;border:1px solid #9b762f;border-radius:23px;background:linear-gradient(145deg,#191919f5,#08090cf7);box-shadow:0 18px 40px #0009,inset 0 1px #fff1}
    .auth-tabs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:23px}.auth-tabs a{text-align:center;padding:13px 8px;border:1px solid #8e6b2c;border-radius:12px;text-decoration:none;color:#d7c18e;font-size:12px;font-weight:900;letter-spacing:1px}.auth-tabs a.active{background:linear-gradient(135deg,#ffe49a,#bd8626);color:#15100a;box-shadow:0 5px 18px #d6ad3d33}
    .auth-box h2{margin:0 0 5px;color:#f2d17a;font-size:22px}.auth-hint{font-size:12px;color:#aaa;margin:0 0 19px}.auth-form{display:grid;gap:9px}.auth-form label{font-size:10px;font-weight:900;letter-spacing:1.3px;color:#c6a65e;margin-top:4px}.auth-input{display:flex;align-items:center;gap:10px;border:1px solid #8b682b;border-radius:13px;background:#050608;padding:0 12px;min-height:54px}.auth-input>span{font-size:19px;color:#e7bf62}.auth-input input{border:0!important;outline:none!important;background:transparent!important;padding:13px 0!important;min-width:0;box-shadow:none!important}.auth-input:focus-within{border-color:#f5d47e;box-shadow:0 0 0 2px #d6ad3d22}.show-pass{border:0;background:transparent;color:#d7b65f;font-size:20px;padding:6px;cursor:pointer}.auth-submit{margin-top:9px;border:1px solid #ffe49a;border-radius:14px;padding:16px;background:linear-gradient(135deg,#ffe69b,#d4a33d 55%,#a8731d);color:#171006;font-weight:1000;font-size:16px;letter-spacing:1px;box-shadow:0 8px 22px #d6ad3d33;cursor:pointer}.auth-submit span{float:right}.auth-foot{text-align:center;color:#c9a653;font-size:10px;font-weight:900;letter-spacing:1px;margin-top:18px}.auth-foot span{padding:0 5px;color:#ffe08a}
    @media(max-width:380px){.auth-hero{padding-top:17px}.auth-crest{width:96px;height:112px}.auth-box{padding:16px 13px}.auth-team{font-size:27px}}
    </style>
    """)

@app.route("/kayit", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if len(username) < 3 or len(password) < 6:
            flash("Kullanıcı adı en az 3, şifre en az 6 karakter olmalı.", "error")
        else:
            try:
                # İlk oluşturulan hesap otomatik olarak kulüp yöneticisi olur.
                first_user = db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
                role = "admin" if first_user else "user"
                db().execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                             (username, generate_password_hash(password), role))
                db().commit()
                if first_user:
                    flash("İlk hesap oluşturuldu ve yönetici yetkisi verildi. Giriş yapabilirsin.")
                else:
                    flash("Kayıt tamamlandı. Yönetici hesabından sana yetki verilmesini iste.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Bu kullanıcı adı zaten alınmış.", "error")
    return page("Kayıt Ol", """
    <div class="auth-screen"><div class="auth-topline"><span>♛ 5/M FUTBOL</span><span>TAKIMA KATIL</span></div>
    <section class="auth-hero"><div class="auth-crest"><span>♛</span><b>5/M</b><small>FUTBOL</small><i>★</i></div><div class="auth-team">AİLEMİZE KATIL</div><div class="auth-slogan">BİR TAKIM, BİR AİLE</div><p>Takımın bir parçası ol.</p></section>
    <section class="auth-box"><div class="auth-tabs"><a href="{{ url_for('login') }}">GİRİŞ YAP</a><a class="active" href="{{ url_for('register') }}">KAYIT OL</a></div>
    <h2>Hesap Oluştur</h2><p class="auth-hint">Takım hesabını oluşturmak için bilgilerini gir.</p>
    <form class="auth-form" method="post"><label>KULLANICI ADI</label><div class="auth-input"><span>♟</span><input name="username" placeholder="En az 3 karakter" required minlength="3" autocomplete="username"></div>
    <label>ŞİFRE</label><div class="auth-input"><span>🔒</span><input type="password" name="password" placeholder="En az 6 karakter" required minlength="6" autocomplete="new-password"></div>
    <button class="auth-submit">KAYIT OL <span>➜</span></button></form><div class="auth-foot">5/M FUTBOL <span>★</span> DAHA GÜÇLÜYÜZ BİRLİKTE</div></section></div>
    <style>body:has(.auth-screen)>header{display:none}body:has(.auth-screen)>footer{display:none}body:has(.auth-screen) main{max-width:620px;margin:0 auto;padding:0 13px 28px}</style>
    """)

@app.route("/cikis")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))

# -------------------- DASHBOARD --------------------

@app.route("/panel")
@login_required
def dashboard():
    c = db()
    counts = {
        "players": c.execute("SELECT COUNT(*) FROM players WHERE active=1").fetchone()[0],
        "matches": c.execute("SELECT COUNT(*) FROM matches").fetchone()[0],
        "wins": c.execute("SELECT COUNT(*) FROM matches WHERE status='Tamamlandı' AND our_score>their_score").fetchone()[0],
        "announcements": c.execute("SELECT COUNT(*) FROM announcements").fetchone()[0],
    }
    upcoming = c.execute("SELECT * FROM matches WHERE status='Planlandı' ORDER BY match_date LIMIT 5").fetchall()
    latest_match = c.execute("SELECT * FROM matches WHERE status='Tamamlandı' ORDER BY match_date DESC LIMIT 1").fetchone()
    news = c.execute("SELECT * FROM announcements ORDER BY id DESC LIMIT 3").fetchall()
    return page("Ana Sayfa", """
    <div class="app-home">
      <section class="club-masthead">
        <div class="club-crest"><span class="crest-crown">♛</span><b>5/M</b><small>FUTBOL</small><span class="crest-ball">⚽</span></div>
        <div class="masthead-copy"><div class="masthead-title">5/M FUTBOL</div><div class="masthead-slogan">“Bir Takım, Bir Aile”</div></div>
        <div class="masthead-mark">♛</div>
      </section>

      <section class="identity-strip">
        <div class="identity-avatar">♟</div>
        <div class="identity-user"><b>{{ user.username }} <span class="gold-crown">♛</span></b><small>{{ 'Yönetici' if user.role=='admin' else 'Takım Üyesi' }}</small></div>
        <div class="identity-divider"></div>
        <div class="identity-team"><span class="mini-crest">5/M</span><div><small>TAKIMIMIZ</small><b>5/M FUTBOL</b></div></div>
      </section>

      <div class="home-section-label">TAKIM MERKEZİ</div>
      <section class="premium-tiles">
        <a class="premium-tile" href="{{ url_for('players') }}"><span class="premium-icon">⚽</span><b>Takımımız</b><small>Kulübümüzü keşfet</small></a>
        <a class="premium-tile" href="{{ url_for('players') }}"><span class="premium-icon">♟</span><b>Kadro</b><small>Oyuncularımız</small></a>
        <a class="premium-tile" href="{{ url_for('tactics') }}"><span class="premium-icon">▤</span><b>Taktikler</b><small>Oyun planlarımız</small></a>
        <a class="premium-tile" href="{{ url_for('matches') }}"><span class="premium-icon">▦</span><b>Maçlar</b><small>Maç sonuçları</small></a>
        <a class="premium-tile" href="{{ url_for('stats') }}"><span class="premium-icon">▥</span><b>Performans</b><small>İstatistikler</small></a>
        <a class="premium-tile" href="{{ url_for('announcements') }}"><span class="premium-icon">📣</span><b>Duyurular</b><small>Güncel haberler</small></a>
        <a class="premium-tile" href="{{ url_for('chat') }}"><span class="premium-icon">▰</span><b>Sohbet</b><small>Takım içi iletişim</small></a>
        <a class="premium-tile" href="{{ url_for('training') }}"><span class="premium-icon">⚒</span><b>Antrenman</b><small>Antrenman kayıtları</small></a>
        <a class="premium-tile" href="{{ url_for('transfers') }}"><span class="premium-icon">⇄</span><b>Transfer</b><small>Transfer haberleri</small></a>
      </section>

      <div class="home-section-label">KULÜP ÖZETİ</div>
      <section class="mini-stats">
        <div><small>OYUNCU</small><b>{{ counts.players }}</b></div>
        <div><small>MAÇ</small><b>{{ counts.matches }}</b></div>
        <div><small>GALİBİYET</small><b>{{ counts.wins }}</b></div>
        <div><small>DUYURU</small><b>{{ counts.announcements }}</b></div>
      </section>

      <section class="last-match-card">
        <div class="cup-icon">🏆</div>
        <div class="last-match-info"><b>Son Maçımız</b>
          {% if latest_match %}<strong>5/M FUTBOL&nbsp; {{ latest_match.our_score }} - {{ latest_match.their_score }} &nbsp;{{ latest_match.opponent }}</strong><small>{{ latest_match.match_date }}</small>
          {% else %}<strong>Henüz tamamlanan maç yok</strong><small>İlk maç sonucunuz burada görünecek</small>{% endif %}
        </div>
        <a class="match-detail-btn" href="{{ url_for('matches') }}">Detaylar ›</a>
      </section>

      <section class="lower-home-grid">
        <div class="home-info-card"><h2>Yaklaşan Maçlar</h2>{% for m in upcoming %}<p><b>{{ m.opponent }}</b><small>{{ m.match_date }}</small></p>{% else %}<p class="home-muted">Planlanmış maç yok.</p>{% endfor %}</div>
        <div class="home-info-card"><h2>Son Duyurular</h2>{% for n in news %}<p><b>{{ n.title }}</b><small>{{ n.created_at }}</small></p>{% else %}<p class="home-muted">Henüz duyuru yok.</p>{% endfor %}</div>
      </section>
      <nav class="app-bottom-nav">
        <a class="selected" href="{{ url_for('dashboard') }}"><span>⌂</span><small>Ana Sayfa</small></a>
        <a href="{{ url_for('matches') }}"><span>🏆</span><small>Lig</small></a>
        <a href="{{ url_for('stats') }}"><span>★</span><small>Performans</small></a>
        <a href="{{ url_for('admin') if user.role=='admin' else url_for('players') }}"><span>⚙</span><small>{{ 'Yönetim' if user.role=='admin' else 'Kadro' }}</small></a>
        <a href="{{ url_for('logout') }}"><span>⇥</span><small>Çıkış</small></a>
      </nav>
    </div>
    <style>
    body:has(.app-home)>header{display:none}
    body:has(.app-home) main{max-width:1120px;padding:0 12px 105px;margin:14px auto}
    body:has(.app-home)>footer{display:none}
    .app-home{--gold:#e9bd55;--gold-light:#ffe49a;color:#f7f7f7}
    .club-masthead{display:flex;align-items:center;justify-content:center;gap:17px;padding:20px 12px 22px;border-bottom:1px solid #8c6b2c;position:relative;overflow:hidden;background:radial-gradient(ellipse at 50% 110%,#73521b44,transparent 65%)}
    .club-masthead:after{content:'';position:absolute;left:8%;right:8%;bottom:0;height:2px;background:linear-gradient(90deg,transparent,var(--gold),transparent);box-shadow:0 0 16px var(--gold)}
    .club-crest{width:84px;height:98px;flex:none;border:2px solid var(--gold);border-radius:42% 42% 48% 48%;display:flex;flex-direction:column;align-items:center;justify-content:center;background:linear-gradient(145deg,#292216,#07080b);box-shadow:0 0 20px #e9bd5533;position:relative;color:var(--gold)}
    .crest-crown{font-size:22px;line-height:19px}.club-crest b{font-size:25px;line-height:27px}.club-crest small{font-size:12px;font-weight:900;letter-spacing:1px}.crest-ball{font-size:20px;line-height:22px}
    .masthead-copy{text-align:center;min-width:0}.masthead-title{font-size:clamp(24px,5.2vw,48px);font-weight:1000;letter-spacing:1px;color:#f4d47e;text-shadow:0 2px 0 #6f4b12,0 0 18px #e9bd5555;white-space:nowrap}.masthead-slogan{color:#f2d58b;font-size:clamp(12px,2.5vw,19px);font-weight:700;margin-top:6px}.masthead-mark{font-size:29px;color:var(--gold);margin-left:3px}
    .identity-strip{display:flex;align-items:center;gap:12px;margin:15px 2px 21px;padding:13px 14px;border:1px solid #a47d31;border-radius:20px;background:linear-gradient(110deg,#171717,#08090b 65%,#211a0d);box-shadow:0 7px 22px #0008}
    .identity-avatar{width:57px;height:57px;flex:none;border-radius:50%;display:grid;place-items:center;font-size:31px;color:#d7d7d7;background:linear-gradient(145deg,#333,#111);border:2px solid #8b8b8b}.identity-user{display:flex;flex-direction:column;gap:4px;min-width:0}.identity-user b{font-size:16px}.identity-user small{color:var(--gold);font-size:13px}.gold-crown{color:var(--gold);font-size:18px}.identity-divider{height:49px;width:1px;background:#9d792f;margin:0 4px 0 auto}.identity-team{display:flex;align-items:center;gap:8px}.mini-crest{border:1px solid var(--gold);color:var(--gold);font-weight:1000;font-size:12px;padding:9px 5px;border-radius:12px}.identity-team div{display:flex;flex-direction:column;gap:4px}.identity-team small{font-size:10px;color:#c3c3c3}.identity-team b{font-size:13px;white-space:nowrap}
    .home-section-label{font-size:11px;letter-spacing:1.8px;color:#c5a65f;font-weight:900;margin:18px 3px 10px}
    .premium-tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
    .premium-tile{min-width:0;min-height:126px;padding:12px 5px 11px;border:1px solid #a27b30;border-radius:17px;text-decoration:none;color:#fff;background:linear-gradient(145deg,#1a1a1a,#050506 72%);box-shadow:inset 0 1px 0 #ffffff10,0 7px 15px #0008;display:flex;flex-direction:column;align-items:center;justify-content:space-between;text-align:center;transition:transform .15s,border-color .15s}
    .premium-tile:active{transform:scale(.97);border-color:#ffe49a}.premium-icon{font-size:34px;line-height:43px;color:var(--gold);filter:drop-shadow(0 0 8px #e9bd5555)}.premium-tile b{font-size:clamp(11px,2.6vw,15px);line-height:1.15}.premium-tile small{font-size:clamp(9px,2vw,11px);line-height:1.15;color:#b9b9b9}
    .mini-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.mini-stats div{border:1px solid #40351f;border-radius:12px;padding:10px 5px;background:#121212;text-align:center;display:flex;flex-direction:column;gap:4px}.mini-stats small{font-size:9px;color:#b7a16e;letter-spacing:.5px}.mini-stats b{font-size:22px;color:var(--gold)}
    .last-match-card{display:flex;align-items:center;gap:10px;margin:17px 0;padding:13px;border:1px solid #bd9137;border-radius:17px;background:linear-gradient(110deg,#17130b,#08090b 70%);box-shadow:0 0 18px #d6ad3d20}.cup-icon{font-size:36px}.last-match-info{display:flex;flex-direction:column;gap:4px;min-width:0;flex:1}.last-match-info>b{font-size:14px;color:var(--gold)}.last-match-info strong{font-size:12px;line-height:1.3}.last-match-info small{font-size:10px;color:#b7b7b7}.match-detail-btn{flex:none;text-decoration:none;color:#171006;font-size:11px;font-weight:900;padding:10px 11px;border-radius:24px;background:linear-gradient(135deg,#ffe28a,#c18b25)}
    .lower-home-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.home-info-card{padding:13px;border:1px solid #383027;border-radius:15px;background:#111}.home-info-card h2{font-size:14px;color:var(--gold)}.home-info-card p{font-size:12px;margin:9px 0}.home-info-card p small{display:block;color:#9b9b9b;margin-top:3px}.home-muted{color:#999}
    .app-bottom-nav{position:fixed;z-index:20;left:0;right:0;bottom:0;display:grid;grid-template-columns:repeat(5,1fr);padding:7px 3px calc(7px + env(safe-area-inset-bottom));background:#070809f2;border-top:1px solid #b58a35;box-shadow:0 -7px 24px #000b;backdrop-filter:blur(14px)}.app-bottom-nav a{padding:5px 1px;text-decoration:none;color:#c7a24d;display:flex;flex-direction:column;align-items:center;gap:2px;background:none;border:0;box-shadow:none}.app-bottom-nav a span{font-size:22px;line-height:25px}.app-bottom-nav a small{font-size:9px;font-weight:800}.app-bottom-nav a.selected{color:#ffe08a;text-shadow:0 0 12px #e9bd5577}
    @media(min-width:700px){.premium-tiles{gap:15px}.premium-tile{min-height:155px;padding:18px}.premium-icon{font-size:43px}.premium-tile b{font-size:16px}.premium-tile small{font-size:12px}.identity-strip{padding:17px 22px}.last-match-info strong{font-size:16px}}
    @media(max-width:360px){.club-crest{width:68px;height:82px}.club-crest b{font-size:21px}.masthead-mark{display:none}.identity-team b{font-size:11px}.identity-avatar{width:48px;height:48px}.premium-tile{min-height:115px}.premium-icon{font-size:29px}}
    </style>
    """, counts=counts, upcoming=upcoming, latest_match=latest_match, news=news)

# -------------------- PLAYERS --------------------

@app.route("/oyuncular", methods=["GET", "POST"])
@login_required
def players():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Oyuncu eklemek için yönetici olmalısın.", "error")
        else:
            name = request.form.get("name", "").strip()
            try:
                number = int(request.form.get("number", "0") or 0)
                if not name:
                    raise ValueError()
                c.execute("INSERT INTO players(name,number,position,photo) VALUES(?,?,?,?)",
                          (name, number, request.form.get("position", "Belirtilmedi"),
                           request.form.get("photo", "").strip()))
                c.commit()
                flash("Oyuncu eklendi.")
            except ValueError:
                flash("Geçerli oyuncu adı ve forma numarası gir.", "error")
    rows = c.execute("SELECT * FROM players WHERE active=1 ORDER BY number,name").fetchall()
    return page("Kadro", """
    <div class="hero"><h1>Oyuncu Kadrosu</h1><p class="muted">Kulübün oyuncu profilleri ve performansları.</p></div>
    {% if user.role=='admin' %}<div class="card"><h2>Oyuncu Ekle</h2><form method="post" class="grid">
    <input name="name" placeholder="Oyuncu adı" required><input name="number" type="number" min="0" placeholder="Forma no">
    <input name="position" placeholder="Mevki (Kaleci, Defans...)"><input name="photo" placeholder="Fotoğraf bağlantısı (isteğe bağlı)">
    <button class="btn">Oyuncuyu Ekle</button></form></div>{% endif %}
    <div class="grid">{% for p in rows %}<div class="card"><div class="player"><div class="avatar">{% if p.photo %}<img src="{{ p.photo }}" alt="Oyuncu">{% else %}{{ p.number }}{% endif %}</div>
    <div><b>{{ p.name }} {% if p.captain %}★{% endif %}</b><div class="muted">#{{ p.number }} · {{ p.position }}</div></div></div>
    <div class="inline" style="margin-top:13px"><span>⚽ {{ p.goals }} gol</span><span>🎯 {{ p.assists }} asist</span><span>Maç: {{ p.appearances }}</span></div>
    {% if user.role=='admin' %}<p><a href="{{ url_for('edit_player', player_id=p.id) }}">Profili düzenle</a></p>{% endif %}</div>{% else %}<div class="card">Henüz oyuncu eklenmemiş.</div>{% endfor %}</div>
    """, rows=rows)

@app.route("/oyuncu/<int:player_id>/duzenle", methods=["GET", "POST"])
@admin_required
def edit_player(player_id):
    c = db()
    p = c.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
    if not p:
        flash("Oyuncu bulunamadı.", "error")
        return redirect(url_for("players"))
    if request.method == "POST":
        try:
            c.execute("""UPDATE players SET name=?,number=?,position=?,photo=?,captain=?,
                         goals=?,assists=?,appearances=?,rating=? WHERE id=?""",
                      (request.form["name"].strip(), int(request.form.get("number", 0)),
                       request.form.get("position", ""), request.form.get("photo", ""),
                       1 if request.form.get("captain") else 0,
                       int(request.form.get("goals", 0)), int(request.form.get("assists", 0)),
                       int(request.form.get("appearances", 0)), float(request.form.get("rating", 0)), player_id))
            c.commit()
            flash("Oyuncu profili güncellendi.")
            return redirect(url_for("players"))
        except (ValueError, KeyError):
            flash("Formdaki sayısal alanları kontrol et.", "error")
    return page("Oyuncu Düzenle", """
    <div class="card"><h2>{{ p.name }} · Oyuncu Düzenle</h2><form method="post" class="stack">
    <label>Ad Soyad</label><input name="name" value="{{ p.name }}" required>
    <label>Forma numarası</label><input name="number" type="number" value="{{ p.number }}">
    <label>Mevki</label><input name="position" value="{{ p.position }}">
    <label>Fotoğraf bağlantısı</label><input name="photo" value="{{ p.photo }}">
    <label>Gol</label><input name="goals" type="number" value="{{ p.goals }}">
    <label>Asist</label><input name="assists" type="number" value="{{ p.assists }}">
    <label>Maç</label><input name="appearances" type="number" value="{{ p.appearances }}">
    <label>Performans puanı (0-10)</label><input name="rating" type="number" step="0.1" min="0" max="10" value="{{ p.rating }}">
    <label><input style="width:auto" type="checkbox" name="captain" {% if p.captain %}checked{% endif %}> Takım kaptanı</label>
    <button class="btn">Kaydet</button></form></div>
    """, p=p)

# -------------------- MATCHES --------------------

@app.route("/maclar", methods=["GET", "POST"])
@login_required
def matches():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Maç eklemek için yönetici olmalısın.", "error")
        else:
            try:
                opponent = request.form["opponent"].strip()
                match_date = request.form["match_date"]
                if not opponent or not match_date:
                    raise ValueError()
                c.execute("INSERT INTO matches(opponent,match_date,venue,notes) VALUES(?,?,?,?)",
                          (opponent, match_date, request.form.get("venue", ""), request.form.get("notes", "")))
                c.commit()
                flash("Maç takvime eklendi.")
            except (ValueError, KeyError):
                flash("Rakip ve tarih zorunludur.", "error")
    rows = c.execute("SELECT * FROM matches ORDER BY match_date DESC").fetchall()
    return page("Maçlar", """
    <div class="hero"><h1>Maç Merkezi</h1><p class="muted">Fikstür, sonuçlar ve maç geçmişi.</p></div>
    {% if user.role=='admin' %}<div class="card"><h2>Yeni Maç</h2><form method="post" class="grid">
    <input name="opponent" placeholder="Rakip takım" required><input type="datetime-local" name="match_date" required>
    <input name="venue" placeholder="Saha / Konum"><input name="notes" placeholder="Not">
    <button class="btn">Maç Ekle</button></form></div>{% endif %}
    <div class="card"><div class="table-wrap"><table><tr><th>Rakip</th><th>Tarih</th><th>Skor</th><th>Durum</th>{% if user.role=='admin' %}<th>İşlem</th>{% endif %}</tr>
    {% for m in rows %}<tr><td>{{ m.opponent }}</td><td>{{ m.match_date }}</td>
    <td>{% if m.our_score is not none %}{{ m.our_score }} - {{ m.their_score }}{% else %}—{% endif %}</td><td>{{ m.status }}</td>
    {% if user.role=='admin' %}<td><a href="{{ url_for('edit_match', match_id=m.id) }}">Sonuç gir</a></td>{% endif %}</tr>{% else %}<tr><td colspan="5">Henüz maç yok.</td></tr>{% endfor %}</table></div></div>
    """, rows=rows)

@app.route("/mac/<int:match_id>", methods=["GET", "POST"])
@admin_required
def edit_match(match_id):
    c = db()
    m = c.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
    if not m:
        flash("Maç bulunamadı.", "error")
        return redirect(url_for("matches"))
    if request.method == "POST":
        try:
            status = request.form.get("status", "Planlandı")
            if status == "Tamamlandı":
                a, b = int(request.form["our_score"]), int(request.form["their_score"])
            else:
                a = b = None
            c.execute("UPDATE matches SET our_score=?,their_score=?,status=?,venue=?,notes=? WHERE id=?",
                      (a, b, status, request.form.get("venue", ""), request.form.get("notes", ""), match_id))
            c.commit()
            flash("Maç bilgileri kaydedildi.")
            return redirect(url_for("matches"))
        except (ValueError, KeyError):
            flash("Skorlar sayı olmalı.", "error")
    return page("Maç Sonucu", """
    <div class="card"><h2>{{ m.opponent }} maçı</h2><form method="post" class="stack">
    <label>Durum</label><select name="status"><option {% if m.status=='Planlandı' %}selected{% endif %}>Planlandı</option><option {% if m.status=='Tamamlandı' %}selected{% endif %}>Tamamlandı</option><option {% if m.status=='Ertelendi' %}selected{% endif %}>Ertelendi</option></select>
    <label>Bizim skor</label><input type="number" min="0" name="our_score" value="{{ m.our_score if m.our_score is not none else 0 }}">
    <label>Rakip skor</label><input type="number" min="0" name="their_score" value="{{ m.their_score if m.their_score is not none else 0 }}">
    <label>Saha</label><input name="venue" value="{{ m.venue }}">
    <label>Not</label><textarea name="notes">{{ m.notes }}</textarea><button class="btn">Kaydet</button></form></div>
    """, m=m)

# -------------------- STATS --------------------

@app.route("/istatistik")
@login_required
def stats():
    c = db()
    scorers = c.execute("SELECT * FROM players WHERE active=1 ORDER BY goals DESC,assists DESC LIMIT 10").fetchall()
    results = c.execute("""SELECT
      SUM(CASE WHEN status='Tamamlandı' AND our_score>their_score THEN 1 ELSE 0 END) wins,
      SUM(CASE WHEN status='Tamamlandı' AND our_score=their_score THEN 1 ELSE 0 END) draws,
      SUM(CASE WHEN status='Tamamlandı' AND our_score<their_score THEN 1 ELSE 0 END) losses,
      SUM(CASE WHEN status='Tamamlandı' THEN 1 ELSE 0 END) played
      FROM matches""").fetchone()
    return page("İstatistik", """
    <div class="hero"><h1>Performans Merkezi</h1><p class="muted">Takım ve oyuncu istatistikleri.</p></div>
    <div class="grid">{% for label,key in [('Oynanan','played'),('Galibiyet','wins'),('Beraberlik','draws'),('Mağlubiyet','losses')] %}
    <div class="card"><div class="muted">{{ label }}</div><div class="stat">{{ results[key] or 0 }}</div></div>{% endfor %}</div>
    <div class="card"><h2>Gol Krallığı ve Asist</h2><div class="table-wrap"><table><tr><th>Oyuncu</th><th>Gol</th><th>Asist</th><th>Maç</th><th>Puan</th></tr>
    {% for p in scorers %}<tr><td>{{ p.name }}</td><td>{{ p.goals }}</td><td>{{ p.assists }}</td><td>{{ p.appearances }}</td><td>{{ '%.1f'|format(p.rating) }}</td></tr>{% else %}<tr><td colspan="5">İstatistik için oyuncu ekleyin.</td></tr>{% endfor %}</table></div></div>
    """, scorers=scorers, results=results)

# -------------------- ANNOUNCEMENTS --------------------

@app.route("/duyurular", methods=["GET", "POST"])
@login_required
def announcements():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Duyuru paylaşmak için yönetici olmalısın.", "error")
        else:
            title = request.form.get("title", "").strip()
            body = request.form.get("body", "").strip()
            if title and body:
                c.execute("INSERT INTO announcements(title,body) VALUES(?,?)", (title, body))
                c.commit()
                flash("Duyuru yayınlandı.")
            else:
                flash("Başlık ve açıklama boş olamaz.", "error")
    rows = c.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
    return page("Duyurular", """
    <div class="hero"><h1>Kulüp Haberleri</h1></div>
    {% if user.role=='admin' %}<div class="card"><h2>Duyuru Yayınla</h2><form method="post" class="stack">
    <input name="title" placeholder="Duyuru başlığı" required><textarea name="body" placeholder="Duyuru içeriği" required></textarea>
    <button class="btn">Yayınla</button></form></div>{% endif %}
    {% for n in rows %}<div class="card"><h2>{{ n.title }}</h2><p>{{ n.body }}</p><small class="muted">{{ n.created_at }}</small></div>{% else %}<div class="card">Henüz duyuru yok.</div>{% endfor %}
    """, rows=rows)

# -------------------- TRAINING / TACTICS / TRANSFERS --------------------

@app.route("/antrenman", methods=["GET", "POST"])
@login_required
def training():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Antrenman eklemek için yönetici olmalısın.", "error")
        else:
            title = request.form.get("title", "").strip()
            date = request.form.get("training_date", "")
            if title and date:
                c.execute("INSERT INTO trainings(title,training_date,details) VALUES(?,?,?)",
                          (title, date, request.form.get("details", "")))
                c.commit()
                flash("Antrenman eklendi.")
            else:
                flash("Başlık ve tarih zorunlu.", "error")
    rows = c.execute("SELECT * FROM trainings ORDER BY training_date DESC").fetchall()
    return page("Antrenman", """
    <div class="hero"><h1>Antrenman Merkezi</h1></div>
    {% if user.role=='admin' %}<div class="card"><h2>Antrenman Planla</h2><form method="post" class="grid">
    <input name="title" placeholder="Antrenman adı" required><input type="datetime-local" name="training_date" required>
    <input name="details" placeholder="Açıklama"><button class="btn">Planla</button></form></div>{% endif %}
    {% for t in rows %}<div class="card"><b>{{ t.title }}</b><p class="muted">{{ t.training_date }}</p>{{ t.details }}</div>{% else %}<div class="card">Planlanmış antrenman yok.</div>{% endfor %}
    """, rows=rows)

@app.route("/taktikler", methods=["GET", "POST"])
@login_required
def tactics():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Taktik eklemek için yönetici olmalısın.", "error")
        else:
            title = request.form.get("title", "").strip()
            if title:
                c.execute("INSERT INTO tactics(title,formation,notes) VALUES(?,?,?)",
                          (title, request.form.get("formation", "4-3-3"), request.form.get("notes", "")))
                c.commit()
                flash("Taktik kaydedildi.")
    rows = c.execute("SELECT * FROM tactics ORDER BY id DESC").fetchall()
    return page("Taktikler", """
    <div class="hero"><h1>Taktik Tahtası</h1><p class="muted">Takımın oyun planları.</p></div>
    {% if user.role=='admin' %}<div class="card"><h2>Taktik Oluştur</h2><form method="post" class="stack">
    <input name="title" placeholder="Taktik adı" required><select name="formation">{% for f in ['4-3-3','4-4-2','4-2-3-1','3-5-2','5-3-2','4-1-4-1'] %}<option>{{ f }}</option>{% endfor %}</select>
    <textarea name="notes" placeholder="Oyuncu görevleri ve taktik notları"></textarea><button class="btn">Kaydet</button></form></div>{% endif %}
    {% for t in rows %}<div class="card"><h2>{{ t.title }}</h2><b>{{ t.formation }}</b><p>{{ t.notes }}</p></div>{% else %}<div class="card">Henüz taktik yok.</div>{% endfor %}
    """, rows=rows)

@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfers():
    c = db()
    if request.method == "POST":
        if current_user()["role"] != "admin":
            flash("Transfer kaydı için yönetici olmalısın.", "error")
        else:
            name = request.form.get("player_name", "").strip()
            action = request.form.get("action", "Transfer")
            if name:
                c.execute("INSERT INTO transfer_log(player_name,action,details) VALUES(?,?,?)",
                          (name, action, request.form.get("details", "")))
                c.commit()
                flash("Transfer hareketi kaydedildi.")
    rows = c.execute("SELECT * FROM transfer_log ORDER BY id DESC").fetchall()
    return page("Transfer", """
    <div class="hero"><h1>Transfer Merkezi</h1><p class="muted">Kulübün transfer geçmişi.</p></div>
    {% if user.role=='admin' %}<div class="card"><h2>Transfer Kaydı</h2><form method="post" class="grid">
    <input name="player_name" placeholder="Oyuncu adı" required><select name="action"><option>Transfer Girişi</option><option>Takımdan Ayrıldı</option><option>Deneme Oyuncusu</option><option>Diğer</option></select>
    <input name="details" placeholder="Açıklama"><button class="btn">Kaydet</button></form></div>{% endif %}
    {% for t in rows %}<div class="card"><b>{{ t.player_name }}</b> · {{ t.action }}<p class="muted">{{ t.details }} · {{ t.created_at }}</p></div>{% else %}<div class="card">Transfer kaydı yok.</div>{% endfor %}
    """, rows=rows)

# -------------------- CHAT --------------------

@app.route("/sohbet", methods=["GET", "POST"])
@login_required
def chat():
    c = db()
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if message:
            c.execute("INSERT INTO messages(user_id,message) VALUES(?,?)",
                      (session["user_id"], message[:1000]))
            c.commit()
            return redirect(url_for("chat"))
    rows = c.execute("""SELECT messages.*, users.username FROM messages
                        LEFT JOIN users ON users.id=messages.user_id
                        ORDER BY messages.id DESC LIMIT 100""").fetchall()
    return page("Sohbet", """
    <div class="hero"><h1>Takım Sohbeti</h1></div>
    <div class="card"><form method="post" class="inline"><input name="message" placeholder="Mesajını yaz..." maxlength="1000" required><button class="btn">Gönder</button></form></div>
    {% for m in rows %}<div class="card"><b>{{ m.username or 'Silinmiş kullanıcı' }}</b><p>{{ m.message }}</p><small class="muted">{{ m.created_at }}</small></div>{% else %}<div class="card">Henüz mesaj yok.</div>{% endfor %}
    """, rows=rows)

# -------------------- ADMIN --------------------

@app.route("/yonetim", methods=["GET", "POST"])
@admin_required
def admin():
    c = db()
    if request.method == "POST":
        action = request.form.get("action")
        user_id = request.form.get("user_id")
        if action == "approve" and user_id:
            # Kayıtlı üyeyi etkin kullanıcı olarak tut; rol yükseltme yalnızca burada yapılır.
            flash("Üyelik onaylandı.")
        elif action == "make_admin" and user_id:
            c.execute("UPDATE users SET role='admin' WHERE id=?", (user_id,))
            c.commit()
            flash("Kullanıcı yönetici yapıldı.")
        elif action == "remove_admin" and user_id:
            if int(user_id) != session["user_id"]:
                c.execute("UPDATE users SET role='user' WHERE id=?", (user_id,))
                c.commit()
                flash("Yönetici yetkisi kaldırıldı.")
        return redirect(url_for("admin"))
    users = c.execute("SELECT id,username,role,created_at FROM users ORDER BY id").fetchall()
    stats = {
        "users": c.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "players": c.execute("SELECT COUNT(*) FROM players WHERE active=1").fetchone()[0],
        "matches": c.execute("SELECT COUNT(*) FROM matches").fetchone()[0],
    }
    return page("Yönetim", """
    <div class="hero"><h1>Yönetim Merkezi</h1><p class="muted">Kulübün üyelerini ve içeriklerini yönet.</p></div>
    <div class="grid"><div class="card">Üyeler<div class="stat">{{ stats.users }}</div></div><div class="card">Oyuncular<div class="stat">{{ stats.players }}</div></div><div class="card">Maçlar<div class="stat">{{ stats.matches }}</div></div></div>
    <div class="card"><h2>Üye Yönetimi</h2><div class="table-wrap"><table><tr><th>Kullanıcı</th><th>Yetki</th><th>Kayıt</th><th>İşlem</th></tr>
    {% for u in users %}<tr><td>{{ u.username }}</td><td>{{ u.role }}</td><td>{{ u.created_at }}</td><td>
    {% if u.role=='user' %}<form method="post"><input type="hidden" name="user_id" value="{{ u.id }}"><button class="btn" name="action" value="make_admin">Yönetici yap</button></form>
    {% elif u.id != user.id %}<form method="post"><input type="hidden" name="user_id" value="{{ u.id }}"><button class="btn secondary" name="action" value="remove_admin">Yetkiyi kaldır</button></form>{% else %}Sen{% endif %}
    </td></tr>{% endfor %}</table></div></div>
    <div class="card"><h2>Hızlı Bağlantılar</h2><div class="inline"><a class="btn" href="{{ url_for('players') }}">Oyuncular</a><a class="btn" href="{{ url_for('matches') }}">Maçlar</a><a class="btn" href="{{ url_for('training') }}">Antrenman</a><a class="btn" href="{{ url_for('tactics') }}">Taktikler</a><a class="btn" href="{{ url_for('transfers') }}">Transfer</a></div></div>
    """, users=users, stats=stats)


@app.route("/manifest.json")
def pwa_manifest():
    manifest = {
        "id": "/", "name": "5/M FUTBOL", "short_name": "5/M FUTBOL",
        "description": "5/M FUTBOL kulüp ve takım yönetim uygulaması",
        "lang": "tr-TR", "start_url": "/", "scope": "/",
        "display": "standalone", "orientation": "portrait",
        "background_color": "#08090c", "theme_color": "#08090c",
        "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}]
    }
    import json
    return Response(json.dumps(manifest, ensure_ascii=False), mimetype="application/manifest+json")

@app.route("/icon.svg")
def pwa_icon():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112" fill="#08090c"/><rect x="18" y="18" width="476" height="476" rx="98" fill="none" stroke="#e4b84f" stroke-width="12"/><path d="M256 74 296 166 396 176 321 242 343 342 256 290 169 342 191 242 116 176 216 166Z" fill="#e4b84f"/><text x="256" y="414" text-anchor="middle" font-family="Arial,sans-serif" font-size="74" font-weight="900" fill="#f5f6f8">5/M</text></svg>'
    return Response(svg, mimetype="image/svg+xml")

@app.route("/sw.js")
def pwa_service_worker():
    js = """const CACHE_NAME = "5m-futbol-shell-v1";
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(["/icon.svg", "/manifest.json"])));
  self.skipWaiting();
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key)))));
  self.clients.claim();
});
// Hesap ve kulüp sayfaları kişiye özeldir; bunları çevrimdışı önbelleğe almayız.
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname === "/manifest.json" || url.pathname === "/icon.svg") {
    event.respondWith(caches.match(event.request).then(cached => cached || fetch(event.request)));
  }
});"""
    return Response(js, mimetype="application/javascript", headers={"Service-Worker-Allowed": "/"})

@app.route("/saglik")
@login_required
def health():
    return {"status": "ok", "app": "5M FUTBOL"}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
