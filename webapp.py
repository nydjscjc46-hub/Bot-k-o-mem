"""Public web verification for Telegram bot users.

Users receive a short-lived one-time ticket from the bot, solve a server-validated
arithmetic challenge in a normal browser, and may explicitly opt into IP logging.
"""

import ipaddress
import logging
import random
import requests
import time
from flask import Flask, jsonify, render_template, request

import config
import database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The existing index.html is at the project root.
app = Flask(__name__, template_folder=".")


@app.after_request
def security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def notify_admins_telegram(text: str):
    """Send a fraud-review notice to configured admins."""
    if not config.BOT_TOKEN:
        logger.warning("BOT_TOKEN is not configured; admin notification skipped")
        return
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    for admin_id in config.ADMIN_IDS:
        try:
            requests.post(url, json={
                "chat_id": admin_id,
                "text": text,
                "parse_mode": "HTML",
            }, timeout=5)
        except Exception as exc:
            logger.warning("Could not notify admin %s: %s", admin_id, exc)


def new_challenge(token):
    """Create a fresh addition question and persist its operands server-side."""
    a, b = random.randint(1, 9), random.randint(1, 9)
    if not database.set_verification_challenge(token, a, b):
        return None
    return a, b


def render_verification(token, a=None, b=None, error=None, status=200):
    return render_template(
        "index.html",
        token=token or "",
        challenge_a=a,
        challenge_b=b,
        error=error,
        bot_username=config.BOT_USERNAME,
    ), status


@app.route("/")
def index():
    return render_verification("", error="Hãy mở liên kết xác minh do bot gửi cho bạn.", status=400)


@app.route("/verify", methods=["GET"])
def verify_page():
    token = request.args.get("token", "")
    if not token or len(token) > 200:
        return render_verification("", error="Liên kết không hợp lệ hoặc đã hết hạn.", status=400)
    ticket = database.get_verification_token(token)
    now = int(time.time())
    if (not ticket or ticket["used_at"] is not None or ticket["expires_at"] < now
            or ticket["attempts"] >= 5):
        return render_verification("", error="Liên kết không hợp lệ, đã dùng hoặc hết hạn. Hãy yêu cầu bot tạo liên kết mới.", status=410)
    challenge = new_challenge(token)
    if not challenge:
        return render_verification("", error="Không thể tạo câu hỏi xác minh. Hãy yêu cầu bot tạo liên kết mới.", status=410)
    return render_verification(token, *challenge)


@app.route("/api/verify", methods=["POST"])
def verify_answer():
    body = request.get_json(silent=True) or {}
    token = body.get("token", "")
    if not isinstance(token, str) or not token or len(token) > 200:
        return jsonify({"ok": False, "error": "Liên kết không hợp lệ."}), 400
    answer_raw = body.get("answer", "")
    try:
        if isinstance(answer_raw, bool) or len(str(answer_raw)) > 4:
            raise ValueError
        answer = int(answer_raw)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Hãy nhập đáp án bằng số."}), 400

    status, user_id = database.finish_verification(token, answer)
    if status == "wrong":
        challenge = new_challenge(token)
        ticket = database.get_verification_token(token)
        if not challenge or not ticket:
            return jsonify({"ok": False, "error": "Liên kết đã hết hạn. Hãy xin liên kết mới."}), 410
        return jsonify({
            "ok": False,
            "error": "Đáp án chưa đúng. Thử câu mới nhé.",
            "challenge": {"a": challenge[0], "b": challenge[1]},
            "attempts_left": max(0, 5 - ticket["attempts"]),
        }), 400
    if status == "locked":
        return jsonify({"ok": False, "error": "Bạn đã nhập sai quá 5 lần. Hãy yêu cầu bot tạo liên kết mới."}), 429
    if status != "ok":
        return jsonify({"ok": False, "error": "Liên kết không hợp lệ, đã dùng hoặc hết hạn. Hãy yêu cầu bot tạo liên kết mới."}), 410

    # IP is recorded only when the person opts in on the page.
    ip = body.get("ip", "") if body.get("collect_ip") is True else ""
    try:
        ip = str(ipaddress.ip_address(ip)) if ip else ""
    except ValueError:
        ip = ""

    if ip:
        database.save_user_ip(user_id, ip)
        same_ip_users = database.get_users_by_ip(ip)
        other_users = [uid for uid in same_ip_users if uid != user_id]
        if other_users:
            names = []
            for uid in other_users[:5]:
                user = database.get_user(uid)
                names.append(user["full_name"] if user else str(uid))
            current = database.get_user(user_id)
            current_name = current["full_name"] if current else str(user_id)
            database.log_fraud(user_id, f"Cùng IP {ip} với {len(other_users)} tài khoản khác: {', '.join(names)}")
            notify_admins_telegram(
                "🚨 <b>DẤU HIỆU CẦN RÀ SOÁT (CÙNG IP)</b>\n\n"
                f"🌐 IP: <code>{ip}</code>\n"
                f"👤 Tài khoản: <b>{current_name}</b> (<code>{user_id}</code>)\n"
                f"👥 Tài khoản khác cùng IP: {', '.join(names)}\n"
                "⚠️ IP trùng không chứng minh clone; có thể do cùng Wi‑Fi, mạng di động hoặc VPN."
            )

    # Tell the user in Telegram as well as updating the shared DB status.
    if config.BOT_TOKEN:
        try:
            requests.post(
                f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage",
                json={
                    "chat_id": user_id,
                    "text": "✅ Bạn đã hoàn thành phép tính xác minh. Hãy quay lại bot để tiếp tục.",
                },
                timeout=5,
            )
        except Exception as exc:
            logger.warning("Could not send verification confirmation to %s: %s", user_id, exc)

    logger.info("Math verification succeeded for user=%s ip_recorded=%s", user_id, bool(ip))
    return jsonify({"ok": True, "ip_recorded": bool(ip)})


@app.route("/health")
def health():
    return jsonify({"ok": True, "time": int(time.time())})


if __name__ == "__main__":
    database.init_db()
    logger.info("Web verification server running on port %s", config.WEBAPP_PORT)
    app.run(host="0.0.0.0", port=config.WEBAPP_PORT, debug=False)
