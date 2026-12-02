"""
CẤU HÌNH BOT - TUYỂN THÀNH VIÊN KÊNH/NHÓM
Lưu ý khi dùng Railway: đặt các giá trị qua BIẾN MÔI TRƯỜNG (Environment Variables)
trên dashboard Railway thay vì sửa file này.
"""

import os
import json

# ===== TOKEN BOT =====
# Never store the real token in source control; set BOT_TOKEN in the host's environment.
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
# Keep this value stable across deploys; only the HMAC hash of a phone is stored.
PHONE_HASH_SECRET = os.environ.get("PHONE_HASH_SECRET") or BOT_TOKEN

# ===== DANH SÁCH KÊNH/NHÓM BẮT THAM GIA =====
# Mỗi phần tử là một dict: name, username (không có @), link
# Khi deploy Railway, set biến CHANNELS dưới dạng JSON:
# [{"name":"📢 Kênh TB","username":"kenh_cua_ban","link":"https://t.me/kenh_cua_ban"}]
CHANNELS_DEFAULT = [
    {
        "name": "📢 Kênh Thông Báo",
        "username": "kenh_thong_bao_cua_ban",
        "link": "https://t.me/kenh_thong_bao_cua_ban",
    },
    {
        "name": "💬 Nhóm Cộng Đồng",
        "username": "nhom_cong_dong_cua_ban",
        "link": "https://t.me/nhom_cong_dong_cua_ban",
    },
]

CHANNELS_ENV = os.environ.get("CHANNELS", "")
if CHANNELS_ENV:
    try:
        CHANNELS = json.loads(CHANNELS_ENV)
    except Exception:
        CHANNELS = CHANNELS_DEFAULT
else:
    CHANNELS = CHANNELS_DEFAULT

# ===== THÔNG TIN BOT =====
BOT_NAME = os.environ.get("BOT_NAME", "BOT TUYỂN MEM")
BOT_USERNAME = os.environ.get("BOT_USERNAME", "your_bot_username")

# ===== CẤU HÌNH GIỚI THIỆU / REWARD =====
DAILY_REWARD = int(os.environ.get("DAILY_REWARD", 100))
REFERRAL_REWARD = int(os.environ.get("REFERRAL_REWARD", 500))
MIN_WITHDRAW = int(os.environ.get("MIN_WITHDRAW", 5000))

# ===== NẠP TIỀN / RÚT TIỀN =====
SUPPORT_INFO = os.environ.get("SUPPORT_INFO", "📞 Liên hệ Admin: @admin_cua_ban")
WITHDRAW_INFO = os.environ.get("WITHDRAW_INFO", "💳 Vui lòng liên hệ admin để xử lý rút tiền.")

# ===== LINK GAME =====
GAME_LINK = os.environ.get("GAME_LINK", "https://t.me/your_game_bot")

# ===== CƠ SỞ DỮ LIỆU =====
DB_NAME = os.environ.get("DB_NAME", "bot_data.db")

# ===== ADMIN =====
# Đặt dưới dạng danh sách ID cách nhau bởi dấu phẩy: 123456,789012
ADMIN_IDS_STR = os.environ.get("ADMIN_IDS", "8835019299")
ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip().isdigit()]

# ===== PORT HEALTH CHECK CỦA RAILWAY =====
WEBAPP_PORT = int(os.environ.get("PORT", 5000))
