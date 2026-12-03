"""
CƠ SỞ DỮ LIỆU - SQLite
Lưu thông tin người dùng, điểm, lịch sử điểm danh, giới thiệu, rút tiền và kho code game.
"""

import sqlite3
import time
import hashlib
import hmac
import secrets
from datetime import datetime
from config import DB_NAME, PHONE_HASH_SECRET, CHANNELS, CHANNELS_DEFAULT, GROUP_LINKS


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
            last_daily INTEGER DEFAULT 0,
            verified_at INTEGER,
            referral_rewarded INTEGER NOT NULL DEFAULT 0,
            phone_hash TEXT,
            phone_verified_at INTEGER,
            captcha_verified_at INTEGER
        )
    """)

    # Migrate databases created before math verification was added.
    user_columns = {row["name"] for row in c.execute("PRAGMA table_info(users)").fetchall()}
    if "verified_at" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN verified_at INTEGER")
    if "referral_rewarded" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN referral_rewarded INTEGER NOT NULL DEFAULT 0")
    if "phone_hash" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN phone_hash TEXT")
    if "phone_verified_at" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN phone_verified_at INTEGER")
    if "captcha_verified_at" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN captcha_verified_at INTEGER")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone_hash ON users(phone_hash) WHERE phone_hash IS NOT NULL")
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at INTEGER NOT NULL)")
    c.execute("""
        CREATE TABLE IF NOT EXISTS bot_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    c.execute(
        "INSERT OR IGNORE INTO bot_settings (key, value) VALUES ('maintenance_mode', '0')"
    )
    if not c.execute("SELECT 1 FROM schema_migrations WHERE version = 2").fetchone():
        # Old code paid at /start. Preserve those credits; same-name pairs were previously held.
        c.execute("""
            UPDATE users AS invitee SET referral_rewarded = 1
            WHERE invited_by IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM users AS inviter
                WHERE inviter.user_id = invitee.invited_by
                  AND inviter.full_name = invitee.full_name
                  AND inviter.full_name IS NOT NULL AND inviter.full_name != ''
            )
        """)
        c.execute("""
            UPDATE users AS invitee SET referral_rewarded = 2
            WHERE invited_by IS NOT NULL AND EXISTS (
                SELECT 1 FROM users AS inviter
                WHERE inviter.user_id = invitee.invited_by
                  AND inviter.full_name = invitee.full_name
                  AND inviter.full_name IS NOT NULL AND inviter.full_name != ''
            )
        """)
        c.execute("INSERT INTO schema_migrations (version, applied_at) VALUES (2, ?)", (int(time.time()),))

    # One-time, short-lived tickets bind a public web challenge to a Telegram user.
    c.execute("""
        CREATE TABLE IF NOT EXISTS verification_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            challenge_a INTEGER,
            challenge_b INTEGER,
            attempts INTEGER NOT NULL DEFAULT 0,
            used_at INTEGER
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

    # Kho code game; mỗi code chỉ được cấp cho một user duy nhất.
    c.execute("""
        CREATE TABLE IF NOT EXISTS game_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE,
            claimed_by INTEGER,
            claimed_at INTEGER,
            created_at INTEGER NOT NULL
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_game_codes_available ON game_codes(game, claimed_by)")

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

    c.execute("""
        CREATE TABLE IF NOT EXISTS captcha_challenges (
            user_id INTEGER PRIMARY KEY,
            answer_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0
        )
    """)

    # Bảng lưu IP khi người dùng chủ động đồng ý ghi nhận trên trang web.
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_ips (
            user_id INTEGER,
            ip TEXT,
            first_seen INTEGER,
            last_seen INTEGER,
            PRIMARY KEY (user_id, ip)
        )
    """)

    # Random first-party browser IDs are stored only as hashes, not as hardware fingerprints.
    c.execute("""
        CREATE TABLE IF NOT EXISTS browser_devices (
            user_id INTEGER NOT NULL,
            device_hash TEXT NOT NULL,
            first_seen INTEGER NOT NULL,
            last_seen INTEGER NOT NULL,
            PRIMARY KEY (user_id, device_hash)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS required_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT,
            chat_id TEXT,
            link TEXT NOT NULL
        )
    """)
    if c.execute("SELECT COUNT(*) FROM required_channels").fetchone()[0] == 0:
        for channel in (CHANNELS or CHANNELS_DEFAULT):
            c.execute(
                "INSERT INTO required_channels (name, username, chat_id, link) VALUES (?, ?, ?, ?)",
                (channel.get("name", "Kênh/nhóm"), channel.get("username"),
                 str(channel["chat_id"]) if channel.get("chat_id") is not None else None,
                 channel.get("link", "https://t.me/")),
            )

    # Các nhóm hiển thị sau khi chia sẻ số điện thoại cũng là nhóm bắt buộc.
    # Bổ sung theo username/link để dữ liệu cũ được cập nhật tự động khi bot khởi động.
    existing_groups = {
        (row["username"] or "").lower()
        for row in c.execute("SELECT username FROM required_channels").fetchall()
    }
    for group_name, group_link in GROUP_LINKS:
        group_username = group_link.rstrip("/").rsplit("/", 1)[-1].lstrip("@").lower()
        if group_username and group_username not in existing_groups:
            c.execute(
                "INSERT INTO required_channels (name, username, chat_id, link) VALUES (?, ?, ?, ?)",
                (group_name, group_username, None, group_link),
            )
            existing_groups.add(group_username)
        elif group_username:
            # Chuẩn hóa tên các bản ghi cũ, loại bỏ icon Unicode khỏi nút/liệt kê.
            c.execute(
                "UPDATE required_channels SET name = ? WHERE username = ? OR link = ?",
                (group_name, group_username, group_link),
            )

    # Xóa các mục mặc định cũ đã bị gỡ khỏi cấu hình.
    # Migration này cần chạy cả trên database đã tạo từ bản trước.
    c.execute(
        "DELETE FROM required_channels WHERE username IN (?, ?) OR link IN (?, ?)",
        (
            "kenh_thong_bao_cua_ban",
            "nhom_cong_dong_cua_ban",
            "https://t.me/kenh_thong_bao_cua_ban",
            "https://t.me/nhom_cong_dong_cua_ban",
        ),
    )

    conn.commit()
    conn.close()


def is_maintenance_mode():
    """Return whether the bot is currently locked for maintenance."""
    conn = get_db()
    row = conn.execute(
        "SELECT value FROM bot_settings WHERE key = 'maintenance_mode'"
    ).fetchone()
    conn.close()
    return bool(row and str(row["value"]).strip() == "1")


def set_maintenance_mode(enabled):
    """Persist the maintenance lock so it survives bot restarts."""
    conn = get_db()
    conn.execute(
        "INSERT INTO bot_settings (key, value) VALUES ('maintenance_mode', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        ("1" if enabled else "0",),
    )
    conn.commit()
    conn.close()


def get_required_channels():
    conn = get_db()
    rows = conn.execute("SELECT id, name, username, chat_id, link FROM required_channels ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def add_required_channel(name, username, chat_id, link):
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM required_channels WHERE (username IS NOT NULL AND username = ?) "
        "OR (chat_id IS NOT NULL AND chat_id = ?) LIMIT 1",
        (username, chat_id),
    ).fetchone()
    if existing:
        conn.close()
        return None
    cursor = conn.execute(
        "INSERT INTO required_channels (name, username, chat_id, link) VALUES (?, ?, ?, ?)",
        (name, username, chat_id, link),
    )
    channel_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return channel_id


def update_required_channel(channel_id, name, username, chat_id, link):
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM required_channels WHERE id != ? AND "
        "((username IS NOT NULL AND username = ?) OR (chat_id IS NOT NULL AND chat_id = ?)) LIMIT 1",
        (channel_id, username, chat_id),
    ).fetchone()
    if existing:
        conn.close()
        return "duplicate"
    cursor = conn.execute(
        "UPDATE required_channels SET name = ?, username = ?, chat_id = ?, link = ? WHERE id = ?",
        (name, username, chat_id, link, channel_id),
    )
    conn.commit()
    updated = cursor.rowcount == 1
    conn.close()
    return "updated" if updated else "missing"


def delete_required_channel(channel_id):
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    count = conn.execute("SELECT COUNT(*) FROM required_channels").fetchone()[0]
    if count <= 1:
        conn.execute("ROLLBACK")
        conn.close()
        return "last"
    cursor = conn.execute("DELETE FROM required_channels WHERE id = ?", (channel_id,))
    deleted = cursor.rowcount == 1
    conn.execute("COMMIT")
    conn.close()
    return "deleted" if deleted else "missing"


def get_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return dict(user) if user else None


def verify_phone(user_id, phone_hash):
    """Verify a unique phone hash; referral rewards settle only after membership and CAPTCHA."""
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    user = conn.execute(
        "SELECT user_id, invited_by, full_name, phone_hash, phone_verified_at, referral_rewarded "
        "FROM users WHERE user_id = ?", (user_id,),
    ).fetchone()
    if not user:
        conn.execute("ROLLBACK")
        conn.close()
        return "missing", None, None

    if user["phone_hash"] and user["phone_hash"] != phone_hash:
        now = int(time.time())
        conn.execute(
            "UPDATE users SET phone_verified_at = COALESCE(phone_verified_at, ?), "
            "referral_rewarded = CASE WHEN invited_by IS NOT NULL AND referral_rewarded = 0 THEN 2 ELSE referral_rewarded END "
            "WHERE user_id = ?",
            (now, user_id),
        )
        conn.execute(
            "INSERT INTO fraud_log (user_id, reason, detected_at) VALUES (?, ?, ?)",
            (user_id, "Tài khoản đã xác minh bằng số điện thoại khác; thưởng giới thiệu cần admin rà soát", now),
        )
        conn.execute("COMMIT")
        conn.close()
        return "changed", user["invited_by"], None

    other = conn.execute(
        "SELECT user_id FROM users WHERE phone_hash = ? AND user_id != ? LIMIT 1",
        (phone_hash, user_id),
    ).fetchone()
    now = int(time.time())
    if other:
        conn.execute(
            "UPDATE users SET phone_verified_at = COALESCE(phone_verified_at, ?) WHERE user_id = ?",
            (now, user_id),
        )
        if user["invited_by"] and user["referral_rewarded"] == 0:
            conn.execute("UPDATE users SET referral_rewarded = 2 WHERE user_id = ?", (user_id,))
        conn.execute(
            "INSERT INTO fraud_log (user_id, reason, detected_at) VALUES (?, ?, ?)",
            (user_id, f"Số điện thoại đã liên kết tài khoản khác ({other['user_id']}); thưởng giới thiệu không tự động duyệt", now),
        )
        conn.execute("COMMIT")
        conn.close()
        return "duplicate", user["invited_by"], other["user_id"]

    conn.execute(
        "UPDATE users SET phone_hash = ?, phone_verified_at = COALESCE(phone_verified_at, ?) WHERE user_id = ?",
        (phone_hash, now, user_id),
    )
    conn.execute("COMMIT")
    conn.close()
    if not user["invited_by"] or user["referral_rewarded"] == 1:
        return "verified", user["invited_by"], None
    if user["referral_rewarded"] == 2:
        return "review", user["invited_by"], None
    return "verified_pending", user["invited_by"], None


def settle_phone_referral(user_id, referral_reward):
    """Pay a referral once, after phone, CAPTCHA, and channel membership checks pass."""
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    invitee = conn.execute(
        "SELECT user_id, invited_by, phone_hash, phone_verified_at, captcha_verified_at, referral_rewarded "
        "FROM users WHERE user_id = ?", (user_id,),
    ).fetchone()
    if not invitee:
        conn.execute("ROLLBACK")
        conn.close()
        return "missing", None, None
    if not invitee["invited_by"]:
        conn.execute("COMMIT")
        conn.close()
        return "none", None, None
    inviter_id = invitee["invited_by"]
    if invitee["referral_rewarded"] == 1:
        conn.execute("COMMIT")
        conn.close()
        return "already_paid", inviter_id, None
    if invitee["referral_rewarded"] == 2:
        conn.execute("COMMIT")
        conn.close()
        return "review", inviter_id, None
    if not invitee["phone_verified_at"] or not invitee["phone_hash"] or not invitee["captcha_verified_at"]:
        conn.execute("COMMIT")
        conn.close()
        return "unverified", inviter_id, None

    now = int(time.time())
    inviter = conn.execute(
        "SELECT phone_verified_at, phone_hash, captcha_verified_at FROM users WHERE user_id = ?", (inviter_id,)
    ).fetchone()
    if (not inviter or not inviter["phone_verified_at"] or not inviter["phone_hash"]
            or not inviter["captcha_verified_at"]):
        reason = "người giới thiệu chưa hoàn tất xác minh số điện thoại/CAPTCHA"
        conn.execute(
            "INSERT INTO fraud_log (user_id, reason, detected_at) VALUES (?, ?, ?)",
            (user_id, f"Giữ thưởng giới thiệu để rà soát: {reason}", now),
        )
        conn.execute("UPDATE users SET referral_rewarded = 2 WHERE user_id = ?", (user_id,))
        conn.execute("COMMIT")
        conn.close()
        return "review", inviter_id, reason

    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (referral_reward, inviter_id))
    conn.execute("UPDATE users SET referral_rewarded = 1 WHERE user_id = ?", (user_id,))
    conn.execute("COMMIT")
    conn.close()
    return "paid", inviter_id, None


def _captcha_answer_hash(user_id, answer):
    secret = (PHONE_HASH_SECRET or "").encode("utf-8")
    if not secret:
        raise RuntimeError("PHONE_HASH_SECRET hoặc BOT_TOKEN chưa được cấu hình")
    payload = f"captcha:{user_id}:{answer.strip().upper()}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def create_captcha_challenge(user_id, answer, ttl_seconds=300):
    now = int(time.time())
    answer_hash = _captcha_answer_hash(user_id, answer)
    conn = get_db()
    conn.execute(
        "INSERT INTO captcha_challenges (user_id, answer_hash, expires_at, attempts) VALUES (?, ?, ?, 0) "
        "ON CONFLICT(user_id) DO UPDATE SET answer_hash = excluded.answer_hash, "
        "expires_at = excluded.expires_at, attempts = 0",
        (user_id, answer_hash, now + ttl_seconds),
    )
    conn.commit()
    conn.close()


def has_pending_captcha(user_id):
    now = int(time.time())
    conn = get_db()
    row = conn.execute(
        "SELECT expires_at FROM captcha_challenges WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row and row["expires_at"] <= now:
        conn.execute("DELETE FROM captcha_challenges WHERE user_id = ?", (user_id,))
        conn.commit()
        row = None
    conn.close()
    return row is not None


def verify_captcha_answer(user_id, answer, max_attempts=5):
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    challenge = conn.execute(
        "SELECT answer_hash, expires_at, attempts FROM captcha_challenges WHERE user_id = ?", (user_id,)
    ).fetchone()
    if not challenge:
        conn.execute("ROLLBACK")
        conn.close()
        return "missing"
    now = int(time.time())
    if challenge["expires_at"] <= now:
        conn.execute("DELETE FROM captcha_challenges WHERE user_id = ?", (user_id,))
        conn.execute("COMMIT")
        conn.close()
        return "expired"
    user = conn.execute("SELECT phone_verified_at FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not user or not user["phone_verified_at"]:
        conn.execute("ROLLBACK")
        conn.close()
        return "unverified"
    candidate = _captcha_answer_hash(user_id, str(answer))
    if hmac.compare_digest(candidate, challenge["answer_hash"]):
        conn.execute("DELETE FROM captcha_challenges WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET captcha_verified_at = ? WHERE user_id = ?", (now, user_id))
        conn.execute("COMMIT")
        conn.close()
        return "ok"
    attempts = challenge["attempts"] + 1
    if attempts >= max_attempts:
        conn.execute("DELETE FROM captcha_challenges WHERE user_id = ?", (user_id,))
        conn.execute("COMMIT")
        conn.close()
        return "exhausted"
    conn.execute("UPDATE captcha_challenges SET attempts = ? WHERE user_id = ?", (attempts, user_id))
    conn.execute("COMMIT")
    conn.close()
    return "wrong"


def create_verification_token(user_id, ttl_seconds=86400):
    """Create a random bearer ticket; only its SHA-256 hash is stored."""
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    conn = get_db()
    conn.execute("DELETE FROM verification_tokens WHERE expires_at < ? OR used_at IS NOT NULL", (now,))
    conn.execute(
        "INSERT INTO verification_tokens (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token_hash, user_id, now, now + ttl_seconds),
    )
    conn.commit()
    conn.close()
    return token


def get_verification_token(token):
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM verification_tokens WHERE token_hash = ?", (token_hash,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def set_verification_challenge(token, a, b):
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    conn = get_db()
    cursor = conn.execute(
        "UPDATE verification_tokens SET challenge_a = ?, challenge_b = ? "
        "WHERE token_hash = ? AND used_at IS NULL AND expires_at >= ?",
        (a, b, token_hash, now),
    )
    conn.commit()
    updated = cursor.rowcount == 1
    conn.close()
    return updated


def finish_verification(token, answer):
    """Atomically validate and consume a ticket. Returns (status, user_id)."""
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT * FROM verification_tokens WHERE token_hash = ?", (token_hash,)
    ).fetchone()
    if not row or row["used_at"] is not None or row["expires_at"] < now:
        conn.execute("ROLLBACK")
        conn.close()
        return "invalid", None
    if row["challenge_a"] is None or row["challenge_b"] is None:
        conn.execute("ROLLBACK")
        conn.close()
        return "invalid", None
    if answer != row["challenge_a"] + row["challenge_b"]:
        conn.execute(
            "UPDATE verification_tokens SET attempts = attempts + 1 WHERE token_hash = ?",
            (token_hash,),
        )
        conn.execute("COMMIT")
        conn.close()
        return "wrong", None
    user_id = row["user_id"]
    conn.execute(
        "UPDATE verification_tokens SET used_at = ? WHERE token_hash = ?", (now, token_hash)
    )
    conn.execute("UPDATE users SET verified_at = ? WHERE user_id = ?", (now, user_id))
    conn.execute("COMMIT")
    conn.close()
    return "ok", user_id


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


# ============================================================
# KHO CODE GAME
# ============================================================
def add_game_code(game, code):
    game = str(game or "").strip().upper()
    code = str(code or "").strip()
    if not game or not code:
        return "invalid"
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO game_codes (game, code, created_at) VALUES (?, ?, ?)",
            (game, code, int(time.time())),
        )
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.rollback()
        return "duplicate"
    finally:
        conn.close()


def get_code_stock():
    conn = get_db()
    rows = conn.execute(
        "SELECT game, COUNT(*) AS available FROM game_codes "
        "WHERE claimed_by IS NULL GROUP BY game ORDER BY game"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def claim_game_code(user_id, game):
    """Atomically cấp một code còn tồn và trả code cho người dùng."""
    game = str(game or "").strip().upper()
    conn = get_db()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id, game, code FROM game_codes "
            "WHERE game = ? AND claimed_by IS NULL ORDER BY id LIMIT 1",
            (game,),
        ).fetchone()
        if not row:
            conn.execute("COMMIT")
            return None
        now = int(time.time())
        conn.execute(
            "UPDATE game_codes SET claimed_by = ?, claimed_at = ? "
            "WHERE id = ? AND claimed_by IS NULL",
            (user_id, now, row["id"]),
        )
        conn.execute("COMMIT")
        return dict(row)
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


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


def get_recent_fraud_logs(limit=20):
    conn = get_db()
    rows = conn.execute(
        "SELECT user_id, reason, detected_at FROM fraud_log ORDER BY detected_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def save_user_ip(user_id, ip):
    """Lưu IP của user sau khi họ chủ động đồng ý trên trang xác minh web."""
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


def save_browser_device(user_id, device_hash):
    """Store a pseudonymous random browser ID hash for anti-referral review."""
    now = int(time.time())
    conn = get_db()
    conn.execute("""
        INSERT INTO browser_devices (user_id, device_hash, first_seen, last_seen)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, device_hash) DO UPDATE SET last_seen = excluded.last_seen
    """, (user_id, device_hash, now, now))
    conn.commit()
    conn.close()


def has_browser_device(user_id):
    conn = get_db()
    found = conn.execute(
        "SELECT 1 FROM browser_devices WHERE user_id = ? LIMIT 1", (user_id,)
    ).fetchone() is not None
    conn.close()
    return found


def settle_referral_reward(user_id, reward, device_hash=None, ip=None):
    """Pay an inviter once, or hold the reward when there are anti-abuse signals."""
    conn = get_db()
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    invitee = conn.execute(
        "SELECT user_id, invited_by, full_name, referral_rewarded FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not invitee or not invitee["invited_by"]:
        conn.execute("COMMIT")
        conn.close()
        return "none", None, [], []
    inviter_id = invitee["invited_by"]
    if invitee["referral_rewarded"] == 1:
        conn.execute("COMMIT")
        conn.close()
        return "already_paid", inviter_id, [], []
    if invitee["referral_rewarded"] == 2:
        conn.execute("COMMIT")
        conn.close()
        return "review", inviter_id, ["đang chờ admin rà soát"], []

    inviter = conn.execute(
        "SELECT user_id, full_name, verified_at FROM users WHERE user_id = ?", (inviter_id,)
    ).fetchone()
    reasons = []
    related_ids = set()
    if not inviter:
        reasons.append("người giới thiệu không còn trong cơ sở dữ liệu")
    elif not inviter["verified_at"]:
        reasons.append("người giới thiệu chưa xác minh tài khoản")
    elif not conn.execute(
        "SELECT 1 FROM browser_devices WHERE user_id = ? LIMIT 1", (inviter_id,)
    ).fetchone():
        reasons.append("người giới thiệu chưa có mã trình duyệt chống lạm dụng")

    if not device_hash:
        reasons.append("người được mời chưa đồng ý cung cấp mã trình duyệt")
    else:
        rows = conn.execute("""
            SELECT DISTINCT d.user_id
            FROM browser_devices d JOIN users u ON u.user_id = d.user_id
            WHERE d.device_hash = ? AND d.user_id != ?
              AND (d.user_id = ? OR u.invited_by = ?)
        """, (device_hash, user_id, inviter_id, inviter_id)).fetchall()
        related_ids.update(row["user_id"] for row in rows)
        if related_ids:
            reasons.append("nhiều tài khoản cùng trình duyệt trong cùng nhánh giới thiệu")

    if ip:
        rows = conn.execute("""
            SELECT DISTINCT ui.user_id
            FROM user_ips ui JOIN users u ON u.user_id = ui.user_id
            WHERE ui.ip = ? AND ui.user_id != ?
              AND (ui.user_id = ? OR u.invited_by = ?)
        """, (ip, user_id, inviter_id, inviter_id)).fetchall()
        related_ids.update(row["user_id"] for row in rows)
        if rows:
            reasons.append("nhiều tài khoản cùng IP trong cùng nhánh giới thiệu")

    if (inviter and invitee["full_name"] and inviter["full_name"]
            and invitee["full_name"].strip().casefold() == inviter["full_name"].strip().casefold()):
        reasons.append("tên hiển thị trùng với người giới thiệu")

    if reasons:
        reason_text = "; ".join(reasons)
        conn.execute(
            "INSERT INTO fraud_log (user_id, reason, detected_at) VALUES (?, ?, ?)",
            (user_id, f"Thưởng giới thiệu giữ để rà soát: {reason_text}", int(time.time())),
        )
        conn.execute("UPDATE users SET referral_rewarded = 2 WHERE user_id = ?", (user_id,))
        conn.execute("COMMIT")
        conn.close()
        return "review", inviter_id, reasons, sorted(related_ids)

    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, inviter_id))
    conn.execute("UPDATE users SET referral_rewarded = 1 WHERE user_id = ?", (user_id,))
    conn.execute("COMMIT")
    conn.close()
    return "paid", inviter_id, [], []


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
