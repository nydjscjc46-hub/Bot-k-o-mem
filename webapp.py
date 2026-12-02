"""
WEBAPP SERVER - MINI APP LẤY IP CHỐNG ĐA NICK
Chạy song song với bot. Cần HTTPS (dùng ngrok/cloudflare tunnel khi develop).

Cách chạy:
    python webapp.py

Sau đó expose ra internet (vd: ngrok http 5000) và đặt URL vào config.WEBAPP_URL
"""

import hashlib
import hmac
import time
import json
import logging
import requests
from urllib.parse import parse_qs
from flask import Flask, request, jsonify, render_template

import config
import database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder="templates")


def notify_admins_telegram(text: str):
    """Gửi cảnh báo đến admin qua Telegram Bot API trực tiếp."""
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    for aid in config.ADMIN_IDS:
        try:
            requests.post(url, json={
                "chat_id": aid,
                "text": text,
                "parse_mode": "HTML"
            }, timeout=5)
        except Exception as e:
            logger.warning(f"Không gửi được cảnh báo cho admin {aid}: {e}")


# ============================================================
# XÁC THỰC TELEGRAM INITDATA (HMAC-SHA256)
# ============================================================

def verify_telegram_init_data(init_data: str) -> dict | None:
    """
    Kiểm tra chữ ký Telegram WebApp initData.
    Trả về dict user nếu hợp lệ, None nếu không.
    """
    try:
        parsed = parse_qs(init_data)
        # parsed values are lists
        data = {k: v[0] for k, v in parsed.items()}
        hash_value = data.pop("hash", None)
        if not hash_value:
            return None

        # Tạo data_check_string
        data_check_string = "\n".join(
            f"{k}={v}" for k, v in sorted(data.items())
        )

        # Secret key = HMAC-SHA256(token, "WebAppData")
        secret_key = hmac.new(
            b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256
        ).digest()

        # Tính hash
        calculated_hash = hmac.new(
            secret_key, data_check_string.encode(), hashlib.sha256
        ).hexdigest()

        if calculated_hash != hash_value:
            logger.warning("Invalid Telegram initData hash")
            return None

        # Parse user info
        user = json.loads(data.get("user", "{}"))
        return user
    except Exception as e:
        logger.error(f"Error verifying initData: {e}")
        return None


# ============================================================
# ROUTES
# ============================================================

@app.route("/")
def index():
    """Trang Mini App - lấy IP và gửi về server."""
    return render_template("index.html")


@app.route("/api/save_ip", methods=["POST"])
def save_ip():
    """
    Nhận IP từ Mini App.
    Body: { "initData": "...", "ip": "1.2.3.4" }
    """
    try:
        body = request.get_json(force=True)
    except Exception:
        return jsonify({"ok": False, "error": "Invalid JSON"}), 400

    init_data = body.get("initData", "")
    ip = body.get("ip", "")

    if not init_data or not ip:
        return jsonify({"ok": False, "error": "Thiếu initData hoặc ip"}), 400

    user = verify_telegram_init_data(init_data)
    if not user:
        return jsonify({"ok": False, "error": "Xác thực Telegram thất bại"}), 401

    user_id = user.get("id")
    if not user_id:
        return jsonify({"ok": False, "error": "Không tìm thấy user_id"}), 400

    # Lưu IP vào DB
    database.save_user_ip(user_id, ip)

    # Kiểm tra xem IP này có user khác dùng không → nghi vấn đa nick
    same_ip_users = database.get_users_by_ip(ip)
    other_users = [uid for uid in same_ip_users if uid != user_id]

    result = {
        "ok": True,
        "ip": ip,
        "user_id": user_id,
        "shared_with": len(other_users),
    }

    # Nếu có từ 2 user khác dùng chung IP → cảnh báo admin
    if len(other_users) >= 1:
        names = []
        for uid in other_users[:5]:
            u = database.get_user(uid)
            names.append(u["full_name"] if u else str(uid))
        database.log_fraud(
            user_id,
            f"Dùng chung IP {ip} với {len(other_users)} nick khác: {', '.join(names)}"
        )
        result["warning"] = (
            f"⚠️ Phát hiện {len(other_users)} nick khác dùng chung IP này!"
        )
        # Gửi cảnh báo tức thì cho admin
        current_user = database.get_user(user_id)
        current_name = current_user["full_name"] if current_user else str(user_id)
        notify_admins_telegram(
            f"🚨 <b>PHÁT HIỆN ĐA NICK (CÙNG IP)</b>\n\n"
            f"🌐 IP: <code>{ip}</code>\n"
            f"👤 Nick mới: <b>{current_name}</b> (<code>{user_id}</code>)\n"
            f"👥 Nick khác cùng IP: {', '.join(names)}\n"
            f"⚠️ Tổng số nick dùng IP này: {len(same_ip_users)}"
        )

    logger.info(f"IP saved: user={user_id} ip={ip} shared_with={len(other_users)}")
    return jsonify(result)


@app.route("/health")
def health():
    return jsonify({"ok": True, "time": int(time.time())})


if __name__ == "__main__":
    database.init_db()
    logger.info(f"WebApp server chạy trên port {config.WEBAPP_PORT}")
    app.run(host="0.0.0.0", port=config.WEBAPP_PORT, debug=False)
