"""
RUN ALL - Chạy cả BOT + WEBAPP trong 1 process (phù hợp Railway free tier)
Sử dụng thread để chạy song song Flask webapp và Telegram bot.
"""

import threading
import logging
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_webapp():
    """Chạy Flask webapp."""
    try:
        from webapp import app
        import config
        # Railway tự gán PORT qua biến môi trường
        import os
        port = int(os.environ.get("PORT", config.WEBAPP_PORT))
        logger.info(f"🌐 WebApp chạy trên port {port}")
        app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Lỗi WebApp: {e}")


def run_bot():
    """Chạy Telegram bot."""
    try:
        from main import main as bot_main
        logger.info("🤖 Bot Telegram đang khởi động...")
        bot_main()
    except Exception as e:
        logger.error(f"Lỗi Bot: {e}")


if __name__ == "__main__":
    import database
    database.init_db()

    # Chạy webapp trong thread riêng
    webapp_thread = threading.Thread(target=run_webapp, daemon=True)
    webapp_thread.start()

    # Đợi webapp khởi động xong
    time.sleep(2)

    # Chạy bot ở thread chính
    run_bot()
