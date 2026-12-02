"""
CƠ SỞ DỮ LIỆU - SQLite
Lưu thông tin người dùng, điểm, lịch sử điểm danh, giới thiệu, rút tiền.
"""

import sqlite3
import time
from datetime import datetime
from config import DB_NAME


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    # Bảng người dùng
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            balance INTEGER DEFAULT 0,
            invited_by INTEGER,
            joined_at INTEGER,
            last_daily INTEGER DEFAULT 0
        )
    """)

    # Bảng lịch sử rút tiền
    c.execute("""
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            status TEXT DEFAULT 'pending',
            created_at INTEGER
        )
    """)

    # Bảng nhiệm vụ
    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            reward INTEGER,
            link TEXT
        )
    """)

    # Bảng nhiệm vụ đã hoàn thành của user
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_tasks (
            user_id INTEGER,
            task_id INTEGER,
            completed_at INTEGER,
            PRIMARY KEY (user_id, task_id)
        )
    """)

    # Bảng user bị cấm
    c.execute("""
        CREATE TABLE IF NOT EXISTS banned (
            user_id INTEGER PRIMARY KEY,
            reason TEXT,
            banned_at INTEGER
        )
    """)

    # Bảng log gian lận / nghi vấn đa nick
    c.execute("""
        CREATE TABLE IF NOT EXISTS fraud_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            reason TEXT,
            detected_at INTEGER
        )
    """)

    # Bảng lưu IP (nếu dùng Mini App / Web App để lấy IP)
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_ips (
            user_id INTEGER,
            ip TEXT,
            first_seen INTEGER,
            last_seen INTEGER,
            PRIMARY KEY (user_id, ip)
        )
    """)

    conn.commit()
    conn.close()


def get_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return dict(user) if user else None


def add_user(user_id, username, full_name, invited_by=None):
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    try:
        c.execute(
            "INSERT INTO users (user_id, username, full_name, invited_by, joined_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, full_name, invited_by, now),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def update_balance(user_id, amount):
    """Cộng/trừ số dư. amount dương là cộng, âm là trừ."""
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()


def get_balance(user_id):
    user = get_user(user_id)
    return user["balance"] if user else 0


def do_daily(user_id):
    """Điểm danh hàng ngày. Trả về (success, message)."""
    from config import DAILY_REWARD
    user = get_user(user_id)
    if not user:
        return False, "❌ Tài khoản không tồn tại."
    now = int(time.time())
    today = datetime.fromtimestamp(now).date()
    last = datetime.fromtimestamp(user["last_daily"]).date() if user["last_daily"] else None
    if last == today:
        return False, "❌ Bạn đã điểm danh hôm nay rồi. Vui lòng quay lại vào ngày mai!"
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ?, last_daily = ? WHERE user_id = ?",
              (DAILY_REWARD, now, user_id))
    conn.commit()
    conn.close()
    return True, f"✅ Điểm danh thành công! +{DAILY_REWARD} điểm"


def get_referral_count(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM users WHERE invited_by = ?", (user_id,))
    count = c.fetchone()["cnt"]
    conn.close()
    return count


def get_top_referrals(limit=10):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT invited_by, COUNT(*) as cnt
        FROM users
        WHERE invited_by IS NOT NULL
        GROUP BY invited_by
        ORDER BY cnt DESC
        LIMIT ?
    """, (limit,))
    rows = c.fetchall()
    result = []
    for row in rows:
        u = get_user(row["invited_by"])
        name = u["full_name"] if u else "Unknown"
        result.append({"name": name, "count": row["cnt"]})
    conn.close()
    return result


def get_total_users():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM users")
    count = c.fetchone()["cnt"]
    conn.close()
    return count


def create_withdrawal(user_id, amount):
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    c.execute("INSERT INTO withdrawals (user_id, amount, created_at) VALUES (?, ?, ?)",
              (user_id, amount, now))
    conn.commit()
    conn.close()


def get_tasks():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tasks")
    tasks = [dict(row) for row in c.fetchall()]
    conn.close()
    return tasks


def complete_task(user_id, task_id, reward):
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    try:
        c.execute("INSERT INTO user_tasks (user_id, task_id, completed_at) VALUES (?, ?, ?)",
                  (user_id, task_id, now))
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def has_completed_task(user_id, task_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT 1 FROM user_tasks WHERE user_id = ? AND task_id = ?", (user_id, task_id))
    result = c.fetchone() is not None
    conn.close()
    return result


# ============================================================
# HÀM CHO ADMIN
# ============================================================

def ban_user(user_id, reason=""):
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    try:
        c.execute("INSERT INTO banned (user_id, reason, banned_at) VALUES (?, ?, ?)",
                  (user_id, reason, now))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def unban_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM banned WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return c.rowcount > 0


def is_banned(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT 1 FROM banned WHERE user_id = ?", (user_id,))
    result = c.fetchone() is not None
    conn.close()
    return result


def get_pending_withdrawals():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM withdrawals WHERE status = 'pending' ORDER BY created_at DESC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def update_withdrawal_status(wid, status):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE withdrawals SET status = ? WHERE id = ?", (status, wid))
    conn.commit()
    conn.close()


def get_withdrawal(wid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM withdrawals WHERE id = ?", (wid,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def add_task(title, reward, link):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO tasks (title, reward, link) VALUES (?, ?, ?)", (title, reward, link))
    conn.commit()
    tid = c.lastrowid
    conn.close()
    return tid


def delete_task(task_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    affected = c.rowcount
    conn.close()
    return affected > 0


def get_all_users(limit=100):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users ORDER BY joined_at DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def search_user(query):
    conn = get_db()
    c = conn.cursor()
    try:
        uid = int(query)
        c.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    except ValueError:
        c.execute("SELECT * FROM users WHERE username LIKE ? OR full_name LIKE ? LIMIT 20",
                  (f"%{query}%", f"%{query}%"))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def add_balance(user_id, amount):
    """Admin cộng/trừ điểm thủ công."""
    update_balance(user_id, amount)


# ============================================================
# CHỐNG ĐA NICK / FRAUD DETECTION
# ============================================================

def log_fraud(user_id, reason):
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    c.execute("INSERT INTO fraud_log (user_id, reason, detected_at) VALUES (?, ?, ?)",
              (user_id, reason, now))
    conn.commit()
    conn.close()


def save_user_ip(user_id, ip):
    """Lưu IP của user (lấy từ Mini App / Web App)."""
    conn = get_db()
    c = conn.cursor()
    now = int(time.time())
    c.execute("""
        INSERT INTO user_ips (user_id, ip, first_seen, last_seen)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, ip) DO UPDATE SET last_seen = ?
    """, (user_id, ip, now, now, now))
    conn.commit()
    conn.close()


def get_users_by_ip(ip):
    """Tìm tất cả user dùng chung 1 IP."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT user_id FROM user_ips WHERE ip = ?", (ip,))
    rows = [r["user_id"] for r in c.fetchall()]
    conn.close()
    return rows


def detect_same_ip_users():
    """Trả về các IP có từ 2 user trở lên (nghi vấn đa nick)."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT ip, COUNT(*) as cnt, GROUP_CONCAT(user_id) as users
        FROM user_ips
        GROUP BY ip
        HAVING cnt >= 2
        ORDER BY cnt DESC
    """)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def detect_same_name_users():
    """Tìm các user có cùng full_name (nghi vấn đa nick)."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT full_name, COUNT(*) as cnt, GROUP_CONCAT(user_id) as users
        FROM users
        WHERE full_name IS NOT NULL AND full_name != ''
        GROUP BY full_name
        HAVING cnt >= 2
        ORDER BY cnt DESC
    """)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def detect_suspicious_referrals():
    """Tìm các user được giới thiệu trong cùng 1 khung giờ (nghi vấn tạo nick ảo)."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT invited_by, COUNT(*) as cnt
        FROM users
        WHERE invited_by IS NOT NULL
        GROUP BY invited_by
        HAVING cnt >= 5
        ORDER BY cnt DESC
    """)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def check_self_referral(user_id, invited_by):
    """Kiểm tra tự giới thiệu (cùng IP / cùng tên)."""
    if invited_by is None:
        return False
    inviter = get_user(invited_by)
    new_user = get_user(user_id)
    if not inviter or not new_user:
        return False
    # Cùng tên
    if inviter["full_name"] and inviter["full_name"] == new_user["full_name"]:
        return True
    return False
