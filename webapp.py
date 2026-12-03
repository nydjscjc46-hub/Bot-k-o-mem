"""Small Flask health endpoint; phone verification is handled only in Telegram."""

import time
from flask import Flask, jsonify, Response

import config

app = Flask(__name__)


@app.route("/")
@app.route("/verify")
def retired_verification():
    bot_username = (config.BOT_USERNAME or "").strip().lstrip("@")
    bot_link = f"https://t.me/{bot_username}" if bot_username and bot_username != "your_bot_username" else "https://telegram.org/"
    body = (
        "<!doctype html><html lang='vi'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Xác minh qua Telegram</title>"
        "<body style='font-family:system-ui,sans-serif;max-width:36rem;margin:12vh auto;padding:1rem;line-height:1.6'>"
        "<h1>📞 Xác minh số điện thoại</h1>"
        "<p>Luồng xác minh trên website đã ngừng hoạt động. Hãy mở bot Telegram, gửi <b>/start</b> "
        "để chia sẻ số điện thoại, tham gia kênh/nhóm và hoàn thành CAPTCHA ảnh ngay trong bot.</p>"
        f"<p><a href='{bot_link}'>Mở bot trên Telegram</a></p>"
        "</body></html>"
    )
    return Response(body, status=410, mimetype="text/html")


@app.route("/api/verify", methods=["POST"])
def retired_api():
    return jsonify({"ok": False, "error": "Xác minh hiện được thực hiện bằng nút chia sẻ contact trong Telegram."}), 410


@app.route("/health")
def health():
    return jsonify({"ok": True, "time": int(time.time())})


if __name__ == "__main__":
    import database
    database.init_db()
    app.run(host="0.0.0.0", port=config.WEBAPP_PORT, debug=False)
