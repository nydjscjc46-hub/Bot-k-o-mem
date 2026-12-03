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
    ("Tham gia nhóm Xombao Code", "https://t.me/xombaocode"),
    ("Tham gia nhóm Sancode Game 2027", "https://t.me/sancodegame2027"),
    ("Tham gia nhóm Code8us Game", "https://t.me/code8usgame"),
    ("Tham gia nhóm Tang Code LLWin", "https://t.me/tangcodellwin"),
    ("Tham gia kênh/nhóm VGHJNNNG", "https://t.me/vghjnnng"),
    ("Tham gia kênh/nhóm Keo Memmmk", "https://t.me/keomemmmk"),
]

# ===== TELEGRAM CUSTOM EMOJI 3D =====
# ID lấy từ emojis3.json; dùng trong nội dung HTML của Telegram.
# Bộ icon này là danh sách được cung cấp trong emojis.json.txt. Các tên là
# semantic alias để main.py có thể dùng icon thống nhất thay cho emoji Unicode.
CUSTOM_EMOJI_IDS = {
    "generic": "5276032951342088188",
    "withdraw": "5424972470023104089",
    "tasks": "5447644880824181073",
    "success": "5440539497383087970",
    "support": "5447203607294265305",
    "stats": "5453902265922376865",
    "phone": "5210956306952758910",
    "security": "5427168083074628963",
    "link": "5449683594425410231",
    "share": "5447183459602669338",
    "daily": "5217822164362739968",
    "referral": "5416117059207572332",
    "account_alt": "5411225014148014586",
    "money": "5406745015365943482",
    "warning": "5244837092042750681",
    "error": "5246762912428603768",
    "admin": "5361741454685256344",
    "gift": "5406683434124859552",
    "game": "5386367538735104399",
    "leaderboard": "5397782960512444700",
    "medal": "5456230168261566428",
    "code": "5456337168781810982",
    "captcha": "5456580414254619349",
    "check": "5454390891466726015",
    "clock": "5409048419211682843",
    "user": "5445355530111437729",
    "users": "5443127283898405358",
    "search": "5235640209852343235",
    "ban": "5237759703198474072",
    "broadcast": "5238083517962793068",
    "menu": "5237911156630232962",
    "info": "5240066289614987080",
    "calendar": "5242195906199035850",
    "chart": "5197371802136892976",
    "shield": "5363938656874673963",
    "alert": "6332246446871418518",
    "lock": "6332545917761098810",
    "arrow": "5224257782013769471",
    "account": "5456140674028019486",
    "phone_alt": "5210952531676504517",
    "community": "5382194935057372936",
}

# ===== CƠ SỞ DỮ LIỆU =====
DB_NAME = os.environ.get("DB_NAME", "bot_data.db")

# ===== ADMIN =====
# Đặt dưới dạng danh sách ID cách nhau bởi dấu phẩy: 123456,789012
ADMIN_IDS_STR = os.environ.get("ADMIN_IDS", "7395517989")
ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip().isdigit()]

# ===== PORT HEALTH CHECK CỦA RAILWAY =====
WEBAPP_PORT = int(os.environ.get("PORT", 5000))
