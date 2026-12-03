"""
CẤU HÌNH BOT - TUYỂN THÀNH VIÊN KÊNH/NHÓM
Lưu ý khi dùng Railway: đặt các giá trị qua BIẾN MÔI TRƯỜNG (Environment Variables)
trên dashboard Railway thay vì sửa file này.
"""

import os
import json

# ===== TOKEN BOT =====
# Railway vẫn nên được cấu hình bằng BOT_TOKEN. Token dự phòng bên dưới được
# chèn theo yêu cầu; nếu chia sẻ mã nguồn, hãy thu hồi token này và tạo token mới.
BOT_TOKEN = (
    os.environ.get("BOT_TOKEN")
    or os.environ.get("TELEGRAM_BOT_TOKEN")
    or "8750817817:AAFLiw8fvGKJ9_YC0F_J6MmDCHiioZlf9cU"
).strip()

# Nên đặt PHONE_HASH_SECRET riêng và giữ cố định giữa các lần deploy. Nếu chưa đặt,
# tạm dùng BOT_TOKEN để tương thích với dữ liệu cũ của dự án.
PHONE_HASH_SECRET = (os.environ.get("PHONE_HASH_SECRET") or BOT_TOKEN).strip()

# ===== DANH SÁCH KÊNH/NHÓM BẮT THAM GIA =====
# Mỗi phần tử là một dict: name, username (không có @), link
# Khi deploy Railway, set biến CHANNELS dưới dạng JSON:
# [{"name":"📢 Kênh TB","username":"kenh_cua_ban","link":"https://t.me/kenh_cua_ban"}]
# Không còn cấu hình mặc định cho kênh thông báo và nhóm cộng đồng.
CHANNELS_DEFAULT = []

CHANNELS_ENV = os.environ.get("CHANNELS", "")
if CHANNELS_ENV:
    try:
        CHANNELS = json.loads(CHANNELS_ENV)
    except Exception:
        CHANNELS = CHANNELS_DEFAULT
else:
    CHANNELS = CHANNELS_DEFAULT

# ===== THÔNG TIN BOT =====
BOT_NAME = os.environ.get("BOT_NAME", "BOT Gift Money")
BOT_USERNAME = os.environ.get("BOT_USERNAME", "makemoneyz705_bot")

# ===== CẤU HÌNH GIỚI THIỆU / REWARD =====
DAILY_REWARD = int(os.environ.get("DAILY_REWARD", 50))
REFERRAL_REWARD = int(os.environ.get("REFERRAL_REWARD", 500))
MIN_WITHDRAW = int(os.environ.get("MIN_WITHDRAW", 10000))

# ===== NẠP TIỀN / RÚT TIỀN =====
SUPPORT_INFO = os.environ.get("SUPPORT_INFO", "📞 Liên hệ Admin: @z705vip")
WITHDRAW_INFO = os.environ.get(
    "WITHDRAW_INFO",
    "💳 <b>HƯỚNG DẪN RÚT QUA NGÂN HÀNG</b>\n"
    "1. Nhập số tiền muốn rút (tối thiểu 10.000đ).\n"
    "2. Gửi cho Admin: tên ngân hàng, số tài khoản, tên chủ tài khoản và số tiền cần rút.\n"
    "3. Kiểm tra lại thông tin trước khi gửi; sai thông tin có thể làm giao dịch chậm xử lý.\n"
    "⏳ Thời gian xử lý: Admin sẽ xác nhận và chuyển khoản sớm nhất có thể."
)

# ===== LINK GAME =====
GAME_LINK = os.environ.get("GAME_LINK", "https://t.me/Rongchiase_hhii_bot")

# ===== NHÓM HIỂN THỊ SAU KHI CHIA SẺ SỐ ĐIỆN THOẠI =====
# Các nhóm này được hiển thị bằng nút tham gia nhanh; không thay thế danh sách
# CHANNELS dùng cho bước kiểm tra thành viên bắt buộc.
GROUP_LINKS = [
    ("📌 Tham gia nhóm Xombao Code", "https://t.me/xombaocode"),
    ("📌 Tham gia nhóm Sancode Game 2027", "https://t.me/sancodegame2027"),
    ("📌 Tham gia nhóm Code8us Game", "https://t.me/code8usgame"),
    ("📌 Tham gia nhóm Tang Code LLWin", "https://t.me/tangcodellwin"),
    ("📌 Tham gia kênh/nhóm VGHJNNNG", "https://t.me/vghjnnng"),
    ("📌 Tham gia kênh/nhóm Keo Memmmk", "https://t.me/keomemmmk"),
]

# ===== TELEGRAM CUSTOM EMOJI 3D =====
# ID lấy từ emojis3.json; dùng trong nội dung HTML của Telegram.
CUSTOM_EMOJI_IDS = {
    "account": "5456140674028019486",
    "daily": "5415655814079723871",
    "referral": "5438496463044752972",
    "tasks": "5447644880824181073",
    "game": "5467538555158943525",
    "withdraw": "5424972470023104089",
    "code": "5449449325434266744",
    "stats": "5453902265922376865",
    "support": "5447203607294265305",
    "menu": "5237911156630232962",
}

# ===== CƠ SỞ DỮ LIỆU =====
DB_NAME = os.environ.get("DB_NAME", "bot_data.db")

# ===== ADMIN =====
# Đặt dưới dạng danh sách ID cách nhau bởi dấu phẩy: 123456,789012
ADMIN_IDS_STR = os.environ.get("ADMIN_IDS", "7395517989")
ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip().isdigit()]

# ===== PORT HEALTH CHECK CỦA RAILWAY =====
WEBAPP_PORT = int(os.environ.get("PORT", 5000))
