"""
BOT TUYỂN THÀNH VIÊN KÊNH/NHÓM - MAIN
Chức năng:
- Bắt người dùng tham gia các kênh/nhóm trước khi dùng
- Menu đầy đủ: Tài Khoản, Điểm Danh, Giới Thiệu, Nhiệm Vụ, Link Game, Rút Tiền, Thống Kê, Hỗ Trợ, Top mời
"""

import logging
import hashlib
import hmac
import re
import secrets
from io import BytesIO
from datetime import datetime
from html import escape as html_escape
from urllib.parse import urlparse
from PIL import Image, ImageDraw, ImageFont
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup,
    KeyboardButton, ReplyKeyboardRemove, InputFile,
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    TypeHandler, ApplicationHandlerStop, filters, ContextTypes
)

import config
import database

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


def custom_emoji(name: str, fallback: str = "●") -> str:
    """Render a Telegram custom emoji as HTML with a safe fallback glyph."""
    emoji_id = config.CUSTOM_EMOJI_IDS.get(name)
    if not emoji_id:
        return fallback
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def button_label(icon: str, label: str) -> str:
    """Label for Telegram keyboard buttons with a clear emoji icon."""
    return f"{icon} {label}"


# Map every emoji used by the bot to one of the supplied Telegram 3D custom
# emoji IDs. This keeps fallbacks readable for clients that do not support
# custom emoji while making all outgoing text consistent.
_EMOJI_3D = {
    "🎁": ("gift", "🎁"), "👇": ("arrow", "👇"), "📌": ("tasks", "📌"),
    "👤": ("user", "👤"), "📅": ("calendar", "📅"), "🤝": ("referral", "🤝"),
    "📋": ("tasks", "📋"), "🎮": ("game", "🎮"), "💸": ("withdraw", "💸"),
    "📊": ("stats", "📊"), "🆘": ("support", "🆘"), "🏆": ("leaderboard", "🏆"),
    "🏠": ("menu", "🏠"), "💡": ("info", "💡"), "💎": ("account_alt", "💎"),
    "🆔": ("info", "🆔"), "💰": ("money", "💰"), "👥": ("users", "👥"),
    "🔐": ("security", "🔐"), "🔗": ("link", "🔗"), "✉️": ("tasks", "✉️"),
    "✉": ("tasks", "✉"), "📉": ("withdraw", "📉"), "💳": ("withdraw", "💳"), "🌐": ("community", "🌐"),
    "🥇": ("medal", "🥇"), "🥈": ("medal", "🥈"), "🥉": ("medal", "🥉"),
    "📞": ("phone", "📞"), "⚠️": ("warning", "⚠️"), "⚠": ("warning", "⚠"),
    "↗️": ("arrow", "↗️"), "↗": ("arrow", "↗"), "📱": ("phone_alt", "📱"),
    "🎉": ("success", "🎉"), "📢": ("community", "📢"), "📦": ("code", "📦"),
    "🛡️": ("admin", "🛡️"), "🛡": ("admin", "🛡"), "🕐": ("clock", "🕐"),
    "🚫": ("ban", "🚫"), "🔍": ("search", "🔍"), "🚨": ("alert", "🚨"), "⏰": ("clock", "⏰"),
    "🧾": ("code", "🧾"), "🔑": ("security", "🔑"), "⌛": ("clock", "⌛"),
    "✅": ("check", "✅"), "❌": ("error", "❌"), "⏳": ("clock", "⏳"),
    "📣": ("community", "📣"),
}
_EMOJI_PATTERN = re.compile("|".join(re.escape(x) for x in sorted(_EMOJI_3D, key=len, reverse=True)))

def emoji_text(value):
    """Replace every known Unicode emoji in outgoing text with Telegram 3D HTML."""
    if not isinstance(value, str):
        return value
    parts = re.split(r"(<tg-emoji\b[^>]*>.*?</tg-emoji>)", value, flags=re.DOTALL)
    for index in range(0, len(parts), 2):
        parts[index] = _EMOJI_PATTERN.sub(
            lambda m: custom_emoji(*_EMOJI_3D[m.group(0)]), parts[index]
        )
    return "".join(parts)

def _set_html_if_needed(value, kwargs):
    rendered = emoji_text(value)
    if rendered != value:
        if "parse_mode" not in kwargs:
            # Một số thông báo plain-text có placeholder như <id>. Escape các
            # placeholder đó trước khi bật HTML, nhưng giữ nguyên các tag hợp lệ.
            rendered = re.sub(
                r"<(?!/?(?:b|i|u|s|code|a|tg-emoji)(?:\s|>))[^>]*>",
                lambda match: html_escape(match.group(0)),
                rendered,
            )
            kwargs["parse_mode"] = "HTML"
    return rendered

async def reply_text_3d(target, text, *args, **kwargs):
    return await target.reply_text(_set_html_if_needed(text, kwargs), *args, **kwargs)

async def edit_text_3d(target, text, *args, **kwargs):
    return await target.edit_text(_set_html_if_needed(text, kwargs), *args, **kwargs)

async def send_message_3d(target, chat_id, text, *args, **kwargs):
    return await target.send_message(chat_id, _set_html_if_needed(text, kwargs), *args, **kwargs)

async def reply_photo_3d(target, *args, **kwargs):
    if "caption" in kwargs:
        kwargs["caption"] = _set_html_if_needed(kwargs["caption"], kwargs)
    return await target.reply_photo(*args, **kwargs)


# ============================================================
# KIỂM TRA THÀNH VIÊN KÊNH/NHÓM (FORCE JOIN)
# ============================================================

async def check_membership(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    """Kiểm tra membership mà không biến lỗi quyền truy cập thành báo sai.

    Telegram có thể từ chối truy vấn thành viên nếu bot chưa được cấp quyền
    quản trị trong kênh/nhóm. Khi đó không đủ dữ liệu để kết luận user chưa
    tham gia, nên chỉ các trạng thái rõ ràng ``left``/``kicked`` mới bị chặn.
    """
    not_joined = []
    channels = database.get_required_channels() or config.CHANNELS
    for ch in channels:
        try:
            # Sử dụng chat_id (nếu là số) hoặc username
            raw_chat_id = ch.get("chat_id")
            if raw_chat_id and str(raw_chat_id).lstrip("-").isdigit():
                chat_id = int(raw_chat_id)
            else:
                username = str(ch.get("username") or "").strip()
                if username and not username.startswith("@"):
                    username = f"@{username}"
                chat_id = raw_chat_id or username
            member = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            status = getattr(member, "status", "")
            status = str(getattr(status, "value", status)).lower()
            if status in ("left", "kicked") or (
                status == "restricted" and not getattr(member, "is_member", False)
            ):
                not_joined.append(ch)
        except Exception as e:
            # Không chặn nhầm người đã tham gia khi bot thiếu quyền truy vấn.
            logger.warning(
                "Không thể xác minh membership của %s (%s); bỏ qua mục này: %s",
                ch.get("name", "kênh/nhóm"),
                ch.get("username") or ch.get("chat_id") or ch.get("link"),
                e,
            )
    return len(not_joined) == 0


async def send_join_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gửi thông báo yêu cầu tham gia các kênh/nhóm."""
    text = (
        f"{custom_emoji('menu', '🎁')} <b>CHÀO MỪNG ĐẾN VỚI {config.BOT_NAME}</b>\n\n"
        f"Vui lòng tham gia lại đầy đủ các kênh/nhóm bên dưới. Nếu bạn đã rời một kênh/nhóm, bot sẽ tạm khóa các chức năng cho đến khi bạn tham gia lại. Sau đó bấm \"<b>Xác Minh</b>\" và hoàn thành CAPTCHA.\n\n"
        f"{custom_emoji('tasks', '👇')} <b>Danh sách kênh/nhóm cần tham gia:</b>\n"
    )
    channels = database.get_required_channels() or config.CHANNELS
    for i, ch in enumerate(channels, 1):
        link = html_escape(ch["link"], quote=True)
        name = html_escape(ch["name"])
        text += f"{i}. {custom_emoji('tasks', '📌')} <a href=\"{link}\">{name}</a>\n"

    keyboard = []
    row = []
    for i, ch in enumerate(channels):
        row.append(InlineKeyboardButton(ch["name"], url=ch["link"]))
        if (i + 1) % 2 == 0:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("Xác Minh", callback_data="verify")])

    reply_markup = InlineKeyboardMarkup(keyboard)

    if update.callback_query:
        await edit_text_3d(update.callback_query.message, text, reply_markup=reply_markup, parse_mode="HTML")
    elif update.message:
        await reply_text_3d(update.message, text, reply_markup=reply_markup, parse_mode="HTML")


# ============================================================
# MENU CHÍNH (REPLY KEYBOARD)
# ============================================================

def main_menu_keyboard():
    # Quick-reply buttons use native emoji glyphs because Telegram does not
    # support <tg-emoji> entities inside ReplyKeyboardButton text.
    keyboard = [
        [KeyboardButton(button_label("👤", "Tài Khoản"))],
        [KeyboardButton(button_label("📅", "Điểm Danh")), KeyboardButton(button_label("🤝", "Giới Thiệu"))],
        [KeyboardButton(button_label("📋", "Nhiệm Vụ")), KeyboardButton(button_label("🎮", "Link Game"))],
        [KeyboardButton(button_label("💸", "Rút Tiền")), KeyboardButton(button_label("🎁", "Rút Code"))],
        [KeyboardButton(button_label("📊", "Thống Kê"))],
        [KeyboardButton(button_label("🆘", "Hỗ Trợ")), KeyboardButton(button_label("🏆", "Top mời"))],
        [KeyboardButton(button_label("🏠", "Menu"))],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, welcome: bool = False):
    text = (
        f"{custom_emoji('menu', '🎁')} <b>CHÀO MỪNG ĐẾN VỚI {config.BOT_NAME}</b>\n\n"
        f"{custom_emoji('account', '✅')} Bạn đã xác minh thành công!\n"
        f"Bạn có thể sử dụng các chức năng bên dưới.\n\n"
        f"{custom_emoji('menu', '💡')} <b>Gợi ý:</b> Điểm danh hàng ngày, hoàn thành nhiệm vụ và giới thiệu bạn bè để nhận điểm thưởng!"
    ) if welcome else f"{custom_emoji('menu', '💡')} <b>MENU CHÍNH</b>\n\nChọn chức năng bên dưới:"

    await reply_text_3d(update.effective_message, text, reply_markup=main_menu_keyboard(), parse_mode="HTML")


# ============================================================
# CÁC CHỨC NĂNG
# ============================================================

async def cmd_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    if not user:
        await reply_text_3d(update.message, "❌ Tài khoản không tồn tại. Vui lòng /start lại.")
        return
    ref_count = database.get_referral_count(user["user_id"])
    joined_date = datetime.fromtimestamp(user["joined_at"]).strftime("%d/%m/%Y")
    text = (
        f"{custom_emoji('account_alt', '💎')} <b>THÔNG TIN TÀI KHOẢN</b>\n\n"
        f"{custom_emoji('user', '👤')} Tên: {user['full_name']}\n"
        f"{custom_emoji('info', '🆔')} ID: <code>{user['user_id']}</code>\n"
        f"{custom_emoji('money', '💰')} Số dư: <b>{user['balance']:,} điểm</b>\n"
        f"{custom_emoji('users', '👥')} Số người giới thiệu: <b>{ref_count}</b>\n"
        f"{custom_emoji('calendar', '📅')} Ngày tham gia: {joined_date}\n\n"
        f"💡 Điểm danh hàng ngày +{config.DAILY_REWARD} điểm!"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    success, msg = database.do_daily(update.effective_user.id)
    await reply_text_3d(update.message, msg)


async def cmd_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    profile = database.get_user(user.id)
    if (not profile or not profile.get("phone_verified_at") or not profile.get("phone_hash")
            or not profile.get("captcha_verified_at")):
        await reply_text_3d(update.message, 
            "🔐 Hãy hoàn tất xác minh số điện thoại và CAPTCHA trước khi tạo link giới thiệu bằng /verify. "
            "Nếu số đã được dùng bởi tài khoản bot khác, bạn vẫn có thể dùng bot nhưng không thể nhận thưởng giới thiệu tự động."
        )
        return
    ref_link = f"https://t.me/{config.BOT_USERNAME}?start={user.id}"
    count = database.get_referral_count(user.id)
    text = (
        f"🤝 <b>CHƯƠNG TRÌNH GIỚI THIỆU</b>\n\n"
        f"Mời mỗi người bạn tham gia, bạn nhận <b>+{config.REFERRAL_REWARD:,}đ/ref</b>!\n\n"
        f"🔗 <b>Link giới thiệu của bạn:</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"👥 Số người đã mời: <b>{count}</b>\n\n"
        f"💡 Chia sẻ link của bạn để mọi người cùng tham gia nhé!"
    )
    keyboard = [[InlineKeyboardButton("🔗 Chia sẻ link", url=f"https://t.me/share/url?url={ref_link}")]]
    await reply_text_3d(update.message, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")


async def cmd_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tasks = database.get_tasks()
    if not tasks:
        await reply_text_3d(update.message, "📋 Hiện chưa có nhiệm vụ nào. Vui lòng quay lại sau!")
        return
    text = f"{custom_emoji('tasks', '✉️')} <b>DANH SÁCH NHIỆM VỤ</b>\n\n"
    keyboard = []
    for t in tasks:
        done = database.has_completed_task(update.effective_user.id, t["id"])
        status = "✅ Đã hoàn thành" if done else "⏳ Chưa hoàn thành"
        text += f"📌 <b>{t['title']}</b>\n"
        text += f"   💰 Phần thưởng: +{t['reward']} điểm\n"
        text += f"   Trạng thái: {status}\n\n"
        if not done:
            keyboard.append([
                InlineKeyboardButton(f"{t['title']} (+{t['reward']})", url=t["link"]),
                InlineKeyboardButton("✅ Hoàn thành", callback_data=f"task_{t['id']}")
            ])
    text += "💡 Nhấn nút để tham gia nhiệm vụ, sau đó bấm \"Hoàn thành\" để nhận thưởng."
    if keyboard:
        await reply_text_3d(update.message, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    else:
        await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_game_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        f"🔗 <b>LINK GAME</b>\n\n"
        f"🎮 Truy cập game tại đây:\n"
        f"<a href=\"{config.GAME_LINK}\">{config.GAME_LINK}</a>"
    )
    keyboard = [[InlineKeyboardButton("🎮 Vào Game Ngay", url=config.GAME_LINK)]]
    await reply_text_3d(update.message, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")


async def cmd_code_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stock = database.get_code_stock()
    if not stock:
        await reply_text_3d(update.message, "🎁 Hiện chưa có code game nào trong kho. Vui lòng quay lại sau!")
        return
    text = f"{custom_emoji('code', '🎁')} <b>RÚT CODE GAME</b>\n\nChọn loại game bạn muốn nhận code:\n"
    keyboard = []
    for item in stock:
        game = html_escape(item["game"])
        text += f"\n🎮 <b>{game}</b>: còn {item['available']} code"
        keyboard.append([
            InlineKeyboardButton(
                f"🎁 Nhận code {item['game']} ({item['available']})",
                callback_data=f"codegame:{item['game']}",
            )
        ])
    await reply_text_3d(update.message, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")


async def cmd_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    balance = user["balance"] if user else 0
    text = (
        f"{custom_emoji('withdraw', '💸')} <b>RÚT TIỀN</b>\n\n"
        f"💰 Số dư hiện tại: <b>{balance:,}đ</b>\n"
        f"📉 Số tiền tối thiểu để rút: <b>{config.MIN_WITHDRAW:,}đ</b>\n\n"
        f"{config.WITHDRAW_INFO}\n\n"
        f"💡 Vui lòng nhập số tiền muốn rút (chỉ nhập số):"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")
    context.user_data["awaiting_withdraw"] = True


async def handle_withdraw_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting_withdraw"):
        return False
    context.user_data["awaiting_withdraw"] = False
    try:
        amount = int(update.message.text)
    except ValueError:
        await reply_text_3d(update.message, "❌ Vui lòng nhập số hợp lệ!")
        return True
    user = database.get_user(update.effective_user.id)
    if amount < config.MIN_WITHDRAW:
        await reply_text_3d(update.message, f"❌ Số tiền tối thiểu để rút là {config.MIN_WITHDRAW:,}đ!")
        return True
    if amount > user["balance"]:
        await reply_text_3d(update.message, "❌ Số tiền yêu cầu lớn hơn số dư!")
        return True
    database.update_balance(update.effective_user.id, -amount)
    database.create_withdrawal(update.effective_user.id, amount)
    text = (
        f"✅ <b>YÊU CẦU RÚT TIỀN ĐÃ GỬI</b>\n\n"
        f"{custom_emoji('money', '💰')} Số tiền: <b>{amount:,}đ</b>\n"
        f"📊 Số dư còn lại: <b>{user['balance'] - amount:,}đ</b>\n\n"
        f"⏳ Admin sẽ xử lý yêu cầu của bạn trong thời gian sớm nhất.\n"
        f"{config.WITHDRAW_INFO}"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")
    return True


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    total = database.get_total_users()
    ref_count = database.get_referral_count(user["user_id"])
    text = (
        f"{custom_emoji('stats', '📊')} <b>THỐNG KÊ</b>\n\n"
        f"🌐 Tổng thành viên bot: <b>{total:,}</b>\n"
        f"💰 Số dư của bạn: <b>{user['balance']:,} điểm</b>\n"
        f"👥 Người bạn đã mời: <b>{ref_count}</b>\n"
        f"🏆 Vị trí của bạn trong bảng xếp hạng giới thiệu!"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        f"{custom_emoji('support', '🆘')} <b>HỖ TRỢ</b>\n\n"
        f"Nếu bạn có bất kỳ thắc mắc nào, vui lòng liên hệ:\n\n"
        f"{config.SUPPORT_INFO}\n\n"
        f"⏰ Thời gian phản hồi: 8h00 - 22h00 hàng ngày"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_top_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    top = database.get_top_referrals(10)
    if not top:
        await reply_text_3d(update.message, "🏆 Chưa có ai trong bảng xếp hạng. Hãy là người đầu tiên!")
        return
    text = f"{custom_emoji('leaderboard', '🏆')} <b>BẢNG XẾP HẠNG GIỚI THIỆU</b>\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, item in enumerate(top):
        medal = medals[i] if i < 3 else f"{i+1}."
        text += f"{medal} {item['name']} - <b>{item['count']}</b> người\n"
    await reply_text_3d(update.message, text, parse_mode="HTML")


PHONE_PROMPT = (
    "📞 XÁC MINH SỐ ĐIỆN THOẠI\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "⚠️ Bạn cần chia sẻ số điện thoại Việt Nam (+84) của chính mình để tiếp tục.\n"
    "↗️ Nhấn nút 📱 Chia sẻ số điện thoại bên dưới!"
)


def phone_request_keyboard():
    return ReplyKeyboardMarkup(
        [[KeyboardButton("Chia sẻ số điện thoại", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


async def send_group_links(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Hiển thị các nhóm quảng bá ngay sau khi xác minh số điện thoại."""
    keyboard = []
    row = []
    for name, link in config.GROUP_LINKS:
        row.append(InlineKeyboardButton(name, url=link))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    await reply_text_3d(update.effective_message, 
        f"{custom_emoji('menu', '🎉')} <b>CẢM ƠN BẠN ĐÃ CHIA SẺ SỐ ĐIỆN THOẠI!</b>\n\n"
        f"{custom_emoji('tasks', '👇')} Nhấn nút bên dưới để tham gia nhanh các nhóm của chúng tôi:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )


async def send_phone_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE, error=None):
    if update.effective_chat and update.effective_chat.type != "private":
        await reply_text_3d(update.effective_message, 
            "🔐 Vui lòng mở chat riêng với bot và gửi /start để chia sẻ số điện thoại an toàn."
        )
        return
    text = PHONE_PROMPT if error is None else f"{error}\n\n{PHONE_PROMPT}"
    await reply_text_3d(update.effective_message, text, reply_markup=phone_request_keyboard())


def normalize_vietnam_mobile(raw_phone):
    """Return a canonical +84 mobile number, or None when it is not a VN mobile."""
    if not raw_phone:
        return None
    digits = re.sub(r"\D", "", str(raw_phone))
    if digits.startswith("0084"):
        national = digits[4:]
    elif digits.startswith("84"):
        national = digits[2:]
    elif digits.startswith("0"):
        national = digits[1:]
    else:
        return None
    if not re.fullmatch(r"[35789]\d{8}", national):
        return None
    return "+84" + national


def phone_digest(normalized_phone):
    secret = (config.PHONE_HASH_SECRET or "").encode("utf-8")
    if not secret:
        raise RuntimeError("PHONE_HASH_SECRET hoặc BOT_TOKEN chưa được cấu hình")
    return hmac.new(secret, normalized_phone.encode("utf-8"), hashlib.sha256).hexdigest()


def render_captcha_image(code):
    width, height = 290, 105
    image = Image.new("RGB", (width, height), (247, 250, 244))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 50)
    except OSError:
        font = ImageFont.load_default(size=48)

    for _ in range(11):
        draw.line(
            (secrets.randbelow(width), secrets.randbelow(height),
             secrets.randbelow(width), secrets.randbelow(height)),
            fill=(secrets.randbelow(100) + 90, secrets.randbelow(100) + 100, secrets.randbelow(100) + 90),
            width=1,
        )
    for index, character in enumerate(code):
        glyph = Image.new("RGBA", (58, 76), (0, 0, 0, 0))
        glyph_draw = ImageDraw.Draw(glyph)
        glyph_draw.text((5, 3), character, font=font, fill=(20, 54, 68, 255), stroke_width=1)
        glyph = glyph.rotate(secrets.randbelow(25) - 12, resample=Image.Resampling.BICUBIC, expand=False)
        image.paste(glyph, (12 + index * 53, 13 + secrets.randbelow(12)), glyph)
    draw = ImageDraw.Draw(image)
    for _ in range(190):
        x, y = secrets.randbelow(width), secrets.randbelow(height)
        draw.point((x, y), fill=(130, 145, 130))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


async def send_captcha_challenge(update: Update, context: ContextTypes.DEFAULT_TYPE):
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(5))
    database.create_captcha_challenge(update.effective_user.id, code)
    photo = InputFile(render_captcha_image(code), filename="captcha.png")
    await reply_photo_3d(update.effective_message, 
        photo=photo,
        caption=(
            "🔐 <b>XÁC MINH CAPTCHA</b>\n\n"
            "Nhập 5 ký tự trong ảnh để tiếp tục sử dụng bot. "
            "Mã có hiệu lực 5 phút; sai 5 lần sẽ cần lấy mã mới bằng /verify."
        ),
        parse_mode="HTML",
    )


# ============================================================
# HÀM HỖ TRỢ ADMIN + CHỐNG ĐA NICK
# ============================================================

def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


async def cmd_maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lock all non-admin bot functions until /baotrixong is used."""
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    database.set_maintenance_mode(True)
    await reply_text_3d(
        update.message,
        f"{custom_emoji('success', '✅')} <b>ĐÃ BẬT CHẾ ĐỘ BẢO TRÌ</b>\n\n"
        f"{custom_emoji('warning', '🛠️')} Bot đã khóa toàn bộ chức năng đối với người dùng.\n"
        f"{custom_emoji('info', '💡')} Dùng <code>/baotrixong</code> để mở lại bot.",
        parse_mode="HTML",
    )


async def cmd_maintenance_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Unlock all bot functions after maintenance."""
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    database.set_maintenance_mode(False)
    await reply_text_3d(
        update.message,
        f"{custom_emoji('success', '✅')} <b>BOT ĐÃ HOẠT ĐỘNG TRỞ LẠI</b>\n\n"
        f"{custom_emoji('menu', '🚀')} Các chức năng đã được mở lại bình thường.",
        parse_mode="HTML",
    )


async def notify_admins(context: ContextTypes.DEFAULT_TYPE, text: str):
    """Gửi cảnh báo đến tất cả admin."""
    for aid in config.ADMIN_IDS:
        try:
            await send_message_3d(context.bot, aid, text, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Không thể gửi thông báo cho admin {aid}: {e}")


async def access_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Block bot use unless an onboarded player is currently in every required channel/group."""
    user = update.effective_user
    if not user or is_admin(user.id):
        return
    message = update.effective_message
    if not message and not update.callback_query:
        return
    if database.is_maintenance_mode():
        await reply_text_3d(
            message,
            f"{custom_emoji('warning', '🛠️')} <b>BOT ĐANG BẢO TRÌ</b>\n\n"
            f"{custom_emoji('clock', '⏳')} Hệ thống đang được nâng cấp. Vui lòng quay lại sau.",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop
    profile = database.get_user(user.id)
    phone_verified = bool(profile and profile.get("phone_verified_at"))
    captcha_verified = bool(profile and profile.get("captcha_verified_at"))
    text = (getattr(message, "text", None) or "").strip()
    command = text.split(maxsplit=1)[0].split("@")[0][1:].lower() if text.startswith("/") else ""

    # Keep onboarding entry points and Telegram's own-contact share available.
    if command in {"start", "verify"} or (message and getattr(message, "contact", None)):
        return
    if not phone_verified:
        if update.callback_query:
            await update.callback_query.answer("📞 Hãy xác minh số điện thoại trước.", show_alert=True)
        await send_phone_prompt(update, context)
        raise ApplicationHandlerStop
    if not captcha_verified:
        if update.callback_query:
            return  # Verification/task callbacks have their own onboarding checks.
        if command:
            await reply_text_3d(message, "🔐 Hãy hoàn tất bước tham gia kênh/nhóm và CAPTCHA bằng /verify trước.")
            raise ApplicationHandlerStop
        return  # Plain text may be the user's CAPTCHA answer.

    if await check_membership(update, context, user.id):
        return
    if update.callback_query:
        await update.callback_query.answer("❌ Bạn đã rời kênh/nhóm bắt buộc. Hãy tham gia lại.", show_alert=True)
    await send_join_message(update, context)
    raise ApplicationHandlerStop


async def settle_referral_after_verification(context: ContextTypes.DEFAULT_TYPE, user_id: int):
    status, inviter_id, reason = database.settle_phone_referral(user_id, config.REFERRAL_REWARD)
    if status == "paid" and inviter_id:
        try:
            await send_message_3d(context.bot, 
                inviter_id,
                f"🎉 Người bạn mời đã xác minh số điện thoại, CAPTCHA và tham gia đủ kênh/nhóm. "
                f"Bạn nhận được +{config.REFERRAL_REWARD} điểm thưởng!",
            )
        except Exception:
            logger.info("Không thể gửi tin nhắn thưởng cho người giới thiệu %s", inviter_id)
    elif status == "review" and reason:
        await notify_admins(
            context,
            f"⚠️ <b>Giữ thưởng giới thiệu để rà soát</b>\nUser <code>{user_id}</code>, "
            f"người giới thiệu <code>{inviter_id}</code>. Lý do: {html_escape(reason)}. "
            "Không tự động cấm tài khoản.",
        )
    return status


# ============================================================
# QUẢN LÝ KÊNH/NHÓM BẮT BUỘC
# ============================================================
def parse_required_channel_target(raw_target):
    target = raw_target.strip()
    if target.startswith("-") and target[1:].isdigit():
        return None, str(int(target))
    username = target[1:] if target.startswith("@") else target
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", username):
        return username.lower(), None
    return None


def validate_required_channel(name, raw_target, link):
    name = name.strip()
    link = link.strip()
    if not name or len(name) > 64:
        return None, "Tên kênh/nhóm phải có từ 1 đến 64 ký tự."
    target_parts = parse_required_channel_target(raw_target)
    if not target_parts:
        return None, "Đối tượng phải là @username công khai hoặc chat_id âm (ví dụ -1001234567890)."
    parsed_link = urlparse(link)
    if parsed_link.scheme != "https" or parsed_link.netloc.lower() not in {
        "t.me", "www.t.me", "telegram.me", "www.telegram.me"
    } or not parsed_link.path.strip("/"):
        return None, "Link phải là link tham gia Telegram dạng https://t.me/..."
    username, chat_id = target_parts
    return (name, username, chat_id, link), None


async def cmd_channels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    channels = database.get_required_channels()
    if not channels:
        await reply_text_3d(update.message, "⚠️ Chưa có kênh/nhóm bắt buộc nào được cấu hình.")
        return
    text = "📢 <b>KÊNH/NHÓM BẮT BUỘC SAU XÁC MINH SỐ</b>\n\n"
    for channel in channels:
        target = channel.get("chat_id") or ("@" + channel["username"] if channel.get("username") else "chưa đặt")
        text += (
            f"<b>#{channel['id']} — {html_escape(channel['name'])}</b>\n"
            f"Đối tượng: <code>{html_escape(str(target))}</code>\n"
            f"Link: {html_escape(channel['link'], quote=True)}\n\n"
        )
    text += (
        "Thêm: <code>/addchannel Tên | @username hoặc -100... | https://t.me/...</code>\n"
        "Sửa: <code>/editchannel ID | Tên | @username hoặc -100... | https://t.me/...</code>\n"
        "Xóa: <code>/delchannel ID</code>"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML", disable_web_page_preview=True)


async def cmd_addchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    parts = " ".join(context.args).split("|")
    if len(parts) != 3:
        await reply_text_3d(update.message, 
            "Cách dùng: /addchannel Tên kênh/nhóm | @username hoặc -100... | https://t.me/..."
        )
        return
    channel, error = validate_required_channel(*parts)
    if error:
        await reply_text_3d(update.message, f"❌ {error}")
        return
    channel_id = database.add_required_channel(*channel)
    if channel_id is None:
        await reply_text_3d(update.message, "⚠️ Kênh/nhóm này đã có trong danh sách. Dùng /channels để xem ID.")
        return
    await reply_text_3d(update.message, 
        f"✅ Đã thêm <b>{html_escape(channel[0])}</b> vào bước tham gia sau xác minh số điện thoại.\n"
        "Cấu hình có hiệu lực ngay; người dùng cần tham gia kênh/nhóm này trước khi mở bot.",
        parse_mode="HTML",
    )


async def cmd_editchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    parts = " ".join(context.args).split("|")
    if len(parts) != 4:
        await reply_text_3d(update.message, 
            "Cách dùng: /editchannel ID | Tên kênh/nhóm | @username hoặc -100... | https://t.me/..."
        )
        return
    try:
        channel_id = int(parts[0].strip())
    except ValueError:
        await reply_text_3d(update.message, "❌ ID không hợp lệ. Dùng /channels để xem ID.")
        return
    channel, error = validate_required_channel(*parts[1:])
    if error:
        await reply_text_3d(update.message, f"❌ {error}")
        return
    result = database.update_required_channel(channel_id, *channel)
    if result == "duplicate":
        await reply_text_3d(update.message, "⚠️ Username/chat_id này đã thuộc một mục khác.")
    elif result == "missing":
        await reply_text_3d(update.message, "❌ Không tìm thấy mục đó. Dùng /channels để xem ID.")
    else:
        await reply_text_3d(update.message, f"✅ Đã cập nhật kênh/nhóm #{channel_id}; cấu hình có hiệu lực ngay.")


async def cmd_delchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    if len(context.args) != 1:
        await reply_text_3d(update.message, "Cách dùng: /delchannel ID (xem ID bằng /channels).")
        return
    try:
        channel_id = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID không hợp lệ. Dùng /channels để xem ID.")
        return
    result = database.delete_required_channel(channel_id)
    if result == "last":
        await reply_text_3d(update.message, "⚠️ Không thể xóa kênh/nhóm cuối cùng; bot phải giữ ít nhất một yêu cầu tham gia.")
    elif result == "missing":
        await reply_text_3d(update.message, "❌ Không tìm thấy mục đó. Dùng /channels để xem ID.")
    else:
        await reply_text_3d(update.message, f"✅ Đã xóa kênh/nhóm #{channel_id}; cấu hình có hiệu lực ngay.")


# ============================================================
# LỆNH ADMIN
# ============================================================
async def cmd_addcode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    parts = " ".join(context.args).split("|", 1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        await reply_text_3d(update.message, 
            "Cách dùng: /addcode GAME | CODE\n"
            "Ví dụ: /addcode US8 | ABC123XYZ"
        )
        return
    game, code = (part.strip() for part in parts)
    result = database.add_game_code(game, code)
    if result == "duplicate":
        await reply_text_3d(update.message, "⚠️ Code này đã tồn tại trong kho.")
    elif result == "invalid":
        await reply_text_3d(update.message, "❌ Tên game và code không được để trống.")
    else:
        await reply_text_3d(update.message, 
            f"✅ Đã thêm code cho game <b>{html_escape(game.upper())}</b>.\n"
            f"📦 Mã kho: <code>{result}</code>",
            parse_mode="HTML",
        )


async def cmd_codes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    stock = database.get_code_stock()
    if not stock:
        await reply_text_3d(update.message, "📦 Kho code hiện đang trống.")
        return
    text = "📦 <b>KHO CODE CÒN LẠI</b>\n\n"
    for item in stock:
        text += f"🎮 <b>{html_escape(item['game'])}</b>: {item['available']} code\n"
    text += "\nThêm code: <code>/addcode GAME | CODE</code>"
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await reply_text_3d(update.message, "❌ Bạn không có quyền sử dụng lệnh này.")
        return
    total = database.get_total_users()
    pending = len(database.get_pending_withdrawals())
    text = (
        f"🛡️ <b>BẢNG ĐIỀU KHIỂN ADMIN</b>\n\n"
        f"👥 Tổng thành viên: <b>{total:,}</b>\n"
        f"💸 Yêu cầu rút tiền chờ duyệt: <b>{pending}</b>\n\n"
        f"📋 <b>Danh sách lệnh:</b>\n"
        f"<b>Kênh/nhóm sau xác minh số:</b>\n"
        f"<code>/channels</code> - Xem danh sách hiện tại\n"
        f"<code>/addchannel Tên | @username hoặc -100... | https://t.me/...</code>\n"
        f"<code>/editchannel ID | Tên | @username hoặc -100... | https://t.me/...</code>\n"
        f"<code>/delchannel ID</code> - Xóa một mục (phải giữ lại ít nhất một)\n"
        f"<code>/withdrawals</code> - Xem yêu cầu rút tiền\n"
        f"<code>/approve &lt;id&gt;</code> - Duyệt rút tiền\n"
        f"<code>/reject &lt;id&gt;</code> - Từ chối rút tiền\n"
        f"<b>Kho code game:</b>\n"
        f"<code>/addcode GAME | CODE</code> - Thêm một code vào kho\n"
        f"<code>/codes</code> - Xem số code còn lại theo game\n"
        f"<code>/addtask &lt;tiền thưởng&gt; | &lt;tiêu đề&gt; | &lt;link&gt;</code>\n"
        f"<code>/deltask &lt;id&gt;</code> - Xóa nhiệm vụ\n"
        f"<code>/tasks</code> - Danh sách nhiệm vụ\n"
        f"<code>/users</code> - Danh sách user (100 gần nhất)\n"
        f"<code>/user &lt;id|tên&gt;</code> - Tìm user\n"
        f"<code>/ban &lt;id&gt; [lý do]</code> - Cấm user\n"
        f"<code>/unban &lt;id&gt;</code> - Bỏ cấm\n"
        f"<code>/addbalance &lt;id&gt; &lt;số điểm&gt;</code> - Cộng/trừ điểm\n"
        f"<code>/broadcast &lt;nội dung&gt;</code> - Gửi tin nhắn cho tất cả user\n"
        f"<code>/fraud</code> - Kiểm tra nghi vấn đa nick\n"
        f"<code>/fraudips</code> - Kiểm tra user dùng chung IP\n"
        f"<code>/baotri</code> - Khóa toàn bộ chức năng người dùng\n"
        f"<code>/baotrixong</code> - Mở lại bot sau bảo trì\n"
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_withdrawals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    rows = database.get_pending_withdrawals()
    if not rows:
        await reply_text_3d(update.message, "✅ Không có yêu cầu rút tiền nào đang chờ.")
        return
    text = "💸 <b>YÊU CẦU RÚT TIỀN CHỜ DUYỆT</b>\n\n"
    for w in rows:
        u = database.get_user(w["user_id"])
        name = u["full_name"] if u else "Unknown"
        date = datetime.fromtimestamp(w["created_at"]).strftime("%d/%m %H:%M")
        text += (
            f"🆔 <b>#{w['id']}</b> | {name} (<code>{w['user_id']}</code>)\n"
            f"💰 {w['amount']:,} điểm | 🕐 {date}\n"
            f"Dùng: <code>/approve {w['id']}</code> hoặc <code>/reject {w['id']}</code>\n\n"
        )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /approve <id>")
        return
    try:
        wid = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID không hợp lệ.")
        return
    w = database.get_withdrawal(wid)
    if not w:
        await reply_text_3d(update.message, "❌ Không tìm thấy yêu cầu này.")
        return
    database.update_withdrawal_status(wid, "approved")
    await reply_text_3d(update.message, f"✅ Đã duyệt yêu cầu rút tiền #{wid}")
    try:
        await send_message_3d(context.bot, 
            w["user_id"],
            f"✅ Yêu cầu rút <b>{w['amount']:,} điểm</b> của bạn đã được duyệt!\n"
            f"Vui lòng kiểm tra tài khoản.",
            parse_mode="HTML"
        )
    except Exception:
        pass


async def cmd_reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /reject <id>")
        return
    try:
        wid = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID không hợp lệ.")
        return
    w = database.get_withdrawal(wid)
    if not w:
        await reply_text_3d(update.message, "❌ Không tìm thấy yêu cầu này.")
        return
    # Hoàn tiền cho user
    database.update_withdrawal_status(wid, "rejected")
    database.update_balance(w["user_id"], w["amount"])
    await reply_text_3d(update.message, f"❌ Đã từ chối #{wid} và hoàn lại {w['amount']:,} điểm")
    try:
        await send_message_3d(context.bot, 
            w["user_id"],
            f"❌ Yêu cầu rút <b>{w['amount']:,} điểm</b> đã bị từ chối.\n"
            f"💰 Đã hoàn lại điểm vào tài khoản của bạn.",
            parse_mode="HTML"
        )
    except Exception:
        pass


async def cmd_addtask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /addtask <tiền thưởng> | <tiêu đề> | <link>")
        return
    parts = " ".join(context.args).split("|")
    if len(parts) < 3:
        await reply_text_3d(update.message, "❌ Sai định dạng. Ví dụ: /addtask 200 | Tham gia kênh X | https://t.me/x")
        return
    try:
        reward = int(parts[0].strip())
    except ValueError:
        await reply_text_3d(update.message, "❌ Tiền thưởng phải là số.")
        return
    title = parts[1].strip()
    link = parts[2].strip()
    tid = database.add_task(title, reward, link)
    await reply_text_3d(update.message, f"✅ Đã thêm nhiệm vụ #{tid}: {title} (+{reward} điểm)")


async def cmd_deltask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /deltask <id>")
        return
    try:
        tid = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID không hợp lệ.")
        return
    if database.delete_task(tid):
        await reply_text_3d(update.message, f"✅ Đã xóa nhiệm vụ #{tid}")
    else:
        await reply_text_3d(update.message, "❌ Không tìm thấy nhiệm vụ này.")


async def cmd_tasks_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    tasks = database.get_tasks()
    if not tasks:
        await reply_text_3d(update.message, "📋 Chưa có nhiệm vụ nào.")
        return
    text = "📋 <b>DANH SÁCH NHIỆM VỤ</b>\n\n"
    for t in tasks:
        text += f"#{t['id']} | {t['title']} | +{t['reward']} điểm\n{t['link']}\n\n"
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    users = database.get_all_users(100)
    if not users:
        await reply_text_3d(update.message, "❌ Chưa có user nào.")
        return
    text = "👥 <b>DANH SÁCH USER (100 gần nhất)</b>\n\n"
    for u in users:
        banned = " 🚫BANNED" if database.is_banned(u["user_id"]) else ""
        text += f"🆔 <code>{u['user_id']}</code> | {u['full_name']} | 💰{u['balance']:,}{banned}\n"
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /user <id|tên>")
        return
    query = " ".join(context.args)
    users = database.search_user(query)
    if not users:
        await reply_text_3d(update.message, "❌ Không tìm thấy user.")
        return
    text = "🔍 <b>KẾT QUẢ TÌM KIẾM</b>\n\n"
    for u in users:
        banned = " 🚫BANNED" if database.is_banned(u["user_id"]) else ""
        ref = database.get_referral_count(u["user_id"])
        text += (
            f"🆔 <code>{u['user_id']}</code>\n"
            f"👤 Tên: {u['full_name']}\n"
            f"💰 Số dư: {u['balance']:,} điểm\n"
            f"👥 Đã mời: {ref} người\n"
            f"🚫 Trạng thái: {'Bị cấm' if banned else 'Hoạt động'}\n\n"
        )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /ban <id> [lý do]")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID phải là số.")
        return
    reason = " ".join(context.args[1:]) if len(context.args) > 1 else "Không có lý do"
    if database.ban_user(uid, reason):
        await reply_text_3d(update.message, f"🚫 Đã cấm user {uid}. Lý do: {reason}")
    else:
        await reply_text_3d(update.message, "⚠️ User này đã bị cấm trước đó.")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /unban <id>")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID phải là số.")
        return
    if database.unban_user(uid):
        await reply_text_3d(update.message, f"✅ Đã bỏ cấm user {uid}")
    else:
        await reply_text_3d(update.message, "❌ User này không bị cấm.")


async def cmd_addbalance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await reply_text_3d(update.message, "❌ Sử dụng: /addbalance <id> <số điểm> (âm để trừ)")
        return
    try:
        uid = int(context.args[0])
        amount = int(context.args[1])
    except ValueError:
        await reply_text_3d(update.message, "❌ ID và số điểm phải là số.")
        return
    database.update_balance(uid, amount)
    await reply_text_3d(update.message, 
        f"✅ Đã {'cộng' if amount >= 0 else 'trừ'} {abs(amount):,} điểm cho user {uid}"
    )


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await reply_text_3d(update.message, "❌ Sử dụng: /broadcast <nội dung>")
        return
    message = " ".join(context.args)
    users = database.get_all_users(100000)
    sent = 0
    failed = 0
    for u in users:
        if database.is_banned(u["user_id"]):
            continue
        try:
            await send_message_3d(context.bot, u["user_id"], message, parse_mode="HTML")
            sent += 1
        except Exception:
            failed += 1
    await reply_text_3d(update.message, f"📢 Đã gửi: {sent} | Thất bại: {failed}")


async def cmd_fraud(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    # Cùng tên
    same_name = database.detect_same_name_users()
    # Nghi vấn referral ảo (>=5 người)
    suspicious = database.detect_suspicious_referrals()
    recent_logs = database.get_recent_fraud_logs(20)

    text = "🚨 <b>KIỂM TRA NGHI VẤN ĐA NICK</b>\n\n"

    text += "👥 <b>User cùng tên:</b>\n"
    if same_name:
        for s in same_name[:20]:
            text += f"• {s['full_name']}: {s['cnt']} nick (ID: {s['users']})\n"
    else:
        text += "✅ Không phát hiện\n"

    text += "\n🤝 <b>Người giới thiệu nhiều nick (≥5):</b>\n"
    if suspicious:
        for s in suspicious[:20]:
            u = database.get_user(s["invited_by"])
            name = u["full_name"] if u else "Unknown"
            text += f"• {name} (<code>{s['invited_by']}</code>): {s['cnt']} người\n"
    else:
        text += "✅ Không phát hiện\n"

    text += "\n🧾 <b>Cảnh báo gần đây (20 mục):</b>\n"
    if recent_logs:
        for row in recent_logs:
            date = datetime.fromtimestamp(row["detected_at"]).strftime("%d/%m %H:%M")
            text += f"• {date} | <code>{row['user_id']}</code> | {html_escape(row['reason'])}\n"
    else:
        text += "✅ Chưa có cảnh báo\n"

    text += (
        "\n💡 <b>Lưu ý:</b> Số điện thoại trùng là tín hiệu để giữ thưởng giới thiệu và rà soát, "
        "không tự động cấm tài khoản. Số thô không được lưu; cơ sở dữ liệu chỉ giữ HMAC. "
        "Tên trùng hoặc IP cũ trùng cũng không đủ để kết luận clone."
    )
    await reply_text_3d(update.message, text, parse_mode="HTML")


async def cmd_fraudips(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    rows = database.detect_same_ip_users()
    text = "🌐 <b>USER DÙNG CHUNG IP</b>\n\n"
    if not rows:
        text += "✅ Không phát hiện user nào dùng chung IP.\n\n"
        text += (
            "💡 Không còn ghi nhận IP từ luồng xác minh hiện tại; danh sách này chỉ có thể chứa dữ liệu cũ.\n"
            "IP trùng là tín hiệu tham khảo, không đủ để kết luận tài khoản clone."
        )
    else:
        for r in rows[:50]:
            text += f"🌐 IP <code>{r['ip']}</code> có {r['cnt']} nick: {r['users']}\n"
    await reply_text_3d(update.message, text, parse_mode="HTML")


# ============================================================
# HANDLERS CHÍNH
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    # Kiểm tra user bị cấm
    if database.is_banned(user.id):
        await reply_text_3d(update.message, "🚫 Tài khoản của bạn đã bị cấm. Vui lòng liên hệ admin.")
        return

    # Xử lý referral
    invited_by = None
    referral_link_not_accepted = False
    if context.args:
        try:
            candidate_id = int(context.args[0])
            inviter = database.get_user(candidate_id)
            if (candidate_id != user.id and inviter and inviter.get("phone_verified_at")
                    and inviter.get("phone_hash") and inviter.get("captcha_verified_at")):
                invited_by = candidate_id
            else:
                referral_link_not_accepted = True
        except ValueError:
            referral_link_not_accepted = True

    # Thêm user vào DB
    added = database.add_user(user.id, user.username, user.full_name, invited_by)
    if added and referral_link_not_accepted:
        await reply_text_3d(update.message, 
            "ℹ️ Link giới thiệu chưa được ghi nhận vì người giới thiệu chưa tồn tại hoặc chưa xác minh số điện thoại."
        )

    profile = database.get_user(user.id)
    if not profile or not profile.get("phone_verified_at"):
        await send_phone_prompt(update, context)
        return
    if not profile.get("captcha_verified_at"):
        await send_join_message(update, context)
        return

    if not await check_membership(update, context, user.id):
        await send_join_message(update, context)
        return
    await settle_referral_after_verification(context, user.id)
    await show_main_menu(update, context, welcome=True)


async def cmd_verify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    profile = database.get_user(update.effective_user.id)
    if not profile:
        await reply_text_3d(update.message, "❌ Vui lòng gửi /start trước khi xác minh.")
        return
    if not profile.get("phone_verified_at"):
        await send_phone_prompt(update, context)
        return
    if not await check_membership(update, context, update.effective_user.id):
        await send_join_message(update, context)
        return
    if not profile.get("captcha_verified_at"):
        await send_captcha_challenge(update, context)
        return
    await settle_referral_after_verification(context, update.effective_user.id)
    await show_main_menu(update, context)


async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    contact = update.effective_message.contact
    if update.effective_chat and update.effective_chat.type != "private":
        await reply_text_3d(update.effective_message, 
            "🔐 Bot không xử lý số điện thoại trong nhóm. Vui lòng mở chat riêng với bot và gửi /start."
        )
        return
    if database.is_banned(user.id):
        await reply_text_3d(update.effective_message, "🚫 Tài khoản của bạn đã bị cấm. Vui lòng liên hệ admin.")
        return
    if contact.user_id != user.id:
        await send_phone_prompt(update, context, "❌ Hãy dùng nút chia sẻ số điện thoại của chính bạn; không gửi contact của người khác.")
        return

    normalized = normalize_vietnam_mobile(contact.phone_number)
    if not normalized:
        await send_phone_prompt(update, context, "❌ Số được chia sẻ không phải số di động Việt Nam hợp lệ (+84).")
        return
    try:
        phone_hash = phone_digest(normalized)
    except RuntimeError:
        logger.exception("Thiếu secret để băm số điện thoại")
        await reply_text_3d(update.effective_message, "⚠️ Bot chưa được cấu hình khóa bảo mật. Vui lòng báo admin.")
        return

    profile = database.get_user(user.id)
    if not profile:
        database.add_user(user.id, user.username, user.full_name)
    status, _, other_id = database.verify_phone(user.id, phone_hash)
    if status == "missing":
        await reply_text_3d(update.effective_message, "❌ Vui lòng gửi /start rồi chia sẻ lại số điện thoại.")
        return

    if status == "duplicate":
        await notify_admins(
            context,
            f"⚠️ <b>Trùng số điện thoại</b>\nUser <code>{user.id}</code> chia sẻ số đã gắn với tài khoản <code>{other_id}</code>. "
            "Không lưu số thô; thưởng giới thiệu của tài khoản này không tự động cộng.",
        )
    elif status == "changed":
        await notify_admins(
            context,
            f"⚠️ <b>Rà soát xác minh điện thoại</b>\nUser <code>{user.id}</code>, trạng thái: <code>{status}</code>. "
            "Thưởng giới thiệu không được tự động cộng.",
        )

    confirmation = "✅ Đã xác minh chia sẻ số điện thoại. Bạn có thể tiếp tục."
    if status == "duplicate" or status == "changed" or status == "review":
        confirmation += "\n⚠️ Thưởng giới thiệu không được cộng tự động và có thể cần admin rà soát."
    await reply_text_3d(update.effective_message, 
        confirmation,
        reply_markup=ReplyKeyboardRemove(),
    )
    await send_group_links(update, context)
    await send_join_message(update, context)


async def verify_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    profile = database.get_user(user.id)
    if not profile or not profile.get("phone_verified_at"):
        await query.answer()
        await send_phone_prompt(update, context)
        return
    if not await check_membership(update, context, user.id):
        await query.answer("❌ Bạn chưa tham gia hết các kênh/nhóm!", show_alert=True)
        await send_join_message(update, context)
        return
    await query.answer()
    if not profile.get("captcha_verified_at"):
        await query.edit_message_text(
            "✅ Bạn đã tham gia đầy đủ các kênh/nhóm. Hoàn thành CAPTCHA trong tin nhắn tiếp theo để mở bot."
        )
        await send_captcha_challenge(update, context)
        return
    await settle_referral_after_verification(context, user.id)
    await query.edit_message_text("✅ Bạn đã tham gia đầy đủ, xác minh số điện thoại và CAPTCHA.")
    await show_main_menu(update, context)


async def task_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = update.effective_user.id
    if database.is_banned(user_id):
        await query.answer("🚫 Tài khoản của bạn đã bị cấm.", show_alert=True)
        return
    profile = database.get_user(user_id)
    if not profile or not profile.get("phone_verified_at"):
        await query.answer()
        await send_phone_prompt(update, context)
        return
    if not profile.get("captcha_verified_at"):
        await query.answer("🔐 Hãy hoàn thành xác minh trước.", show_alert=True)
        if await check_membership(update, context, user_id):
            await send_captcha_challenge(update, context)
        else:
            await send_join_message(update, context)
        return
    if not await check_membership(update, context, user_id):
        await query.answer("❌ Bạn chưa tham gia hết các kênh/nhóm!", show_alert=True)
        await send_join_message(update, context)
        return
    task_id = int(query.data.split("_")[1])
    tasks = {t["id"]: t for t in database.get_tasks()}
    task = tasks.get(task_id)
    if not task:
        await query.answer("❌ Nhiệm vụ không tồn tại!", show_alert=True)
        return
    success = database.complete_task(update.effective_user.id, task_id, task["reward"])
    if success:
        await query.answer(f"✅ Hoàn thành! +{task['reward']} điểm", show_alert=True)
    else:
        await query.answer("❌ Bạn đã hoàn thành nhiệm vụ này rồi!", show_alert=True)
    # Refresh danh sách nhiệm vụ
    await cmd_tasks(update, context)


async def code_game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    game = query.data.split(":", 1)[1].strip().upper()
    if not re.fullmatch(r"[A-Z0-9_]{1,32}", game):
        await query.answer("❌ Loại game không hợp lệ.", show_alert=True)
        return
    claimed = database.claim_game_code(update.effective_user.id, game)
    if not claimed:
        await query.answer("⚠️ Code game này đã hết. Vui lòng chọn game khác.", show_alert=True)
        return
    await query.answer("✅ Đã cấp code cho bạn!")
    await reply_text_3d(query.message, 
        f"🎁 <b>CODE GAME {html_escape(game)}</b>\n\n"
        f"🔑 Mã code của bạn: <code>{html_escape(claimed['code'])}</code>\n\n"
        "⚠️ Mỗi code chỉ được nhận một lần. Vui lòng lưu lại mã trước khi sử dụng.",
        parse_mode="HTML",
    )


async def handle_captcha_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    result = database.verify_captcha_answer(user_id, update.message.text or "")
    if result == "ok":
        if not await check_membership(update, context, user_id):
            await reply_text_3d(update.message, "⚠️ CAPTCHA đúng, nhưng bạn chưa tham gia đủ kênh/nhóm.")
            await send_join_message(update, context)
            return
        await reply_text_3d(update.message, "✅ CAPTCHA chính xác! Bạn đã xác minh thành công.")
        await settle_referral_after_verification(context, user_id)
        await show_main_menu(update, context, welcome=True)
    elif result == "wrong":
        await reply_text_3d(update.message, "❌ Mã CAPTCHA chưa đúng. Hãy thử lại; mã hết hạn sau 5 phút.")
    elif result == "exhausted":
        await reply_text_3d(update.message, "❌ Bạn đã nhập sai 5 lần. Đây là CAPTCHA mới:")
        await send_captcha_challenge(update, context)
    elif result in ("expired", "missing"):
        await reply_text_3d(update.message, "⌛ CAPTCHA đã hết hạn hoặc không còn hiệu lực. Đây là mã mới:")
        await send_captcha_challenge(update, context)
    else:
        await send_phone_prompt(update, context)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    # Kiểm tra user bị cấm
    if database.is_banned(user_id):
        await reply_text_3d(update.message, "🚫 Tài khoản của bạn đã bị cấm. Vui lòng liên hệ admin.")
        return

    if database.has_pending_captcha(user_id):
        await handle_captcha_answer(update, context)
        return

    profile = database.get_user(user_id)
    if not profile or not profile.get("phone_verified_at"):
        await send_phone_prompt(update, context)
        return
    if not profile.get("captcha_verified_at"):
        if await check_membership(update, context, user_id):
            await send_captcha_challenge(update, context)
        else:
            await send_join_message(update, context)
        return

    if not await check_membership(update, context, user_id):
        await send_join_message(update, context)
        return

    # Xử lý rút tiền trước
    if await handle_withdraw_amount(update, context):
        return

    # Các nút menu mới có tiền tố emoji; chuẩn hóa lại để vẫn khớp với
    # tên chức năng cũ và không làm thay đổi dữ liệu người dùng nhập.
    text = re.sub(r"^[^\wÀ-ỹ]+\s*", "", update.message.text or "", flags=re.UNICODE)
    handlers = {
        "Tài Khoản": cmd_account,
        "Điểm Danh": cmd_daily,
        "Giới Thiệu": cmd_referral,
        "Nhiệm Vụ": cmd_tasks,
        "Link Game": cmd_game_link,
        "Rút Tiền": cmd_withdraw,
        "Rút Code": cmd_code_withdraw,
        "Thống Kê": cmd_stats,
        "Hỗ Trợ": cmd_support,
        "Top mời": cmd_top_referrals,
        "Menu": lambda u, c: show_main_menu(u, c),
    }

    handler = handlers.get(text)
    if handler:
        await handler(update, context)
    else:
        await show_main_menu(update, context)


# ============================================================
# KHỞI CHẠY BOT
# ============================================================

def main():
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "Chưa cấu hình BOT_TOKEN. Hãy vào Railway > Variables, "
            "tạo BOT_TOKEN và dán token mới từ @BotFather vào đó."
        )
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", config.BOT_TOKEN):
        raise RuntimeError(
            "BOT_TOKEN không đúng định dạng. Hãy tạo/copy lại token mới từ @BotFather "
            "và không thêm dấu nháy hoặc khoảng trắng."
        )
    database.init_db()
    application = Application.builder().token(config.BOT_TOKEN).build()

    application.add_handler(TypeHandler(Update, access_gate), group=-1)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("verify", cmd_verify))
    application.add_handler(CallbackQueryHandler(verify_callback, pattern="^verify$"))
    application.add_handler(CallbackQueryHandler(task_callback, pattern="^task_"))
    application.add_handler(CallbackQueryHandler(code_game_callback, pattern="^codegame:"))
    application.add_handler(MessageHandler(filters.CONTACT, handle_contact))

    # Lệnh Admin
    application.add_handler(CommandHandler("baotri", cmd_maintenance))
    application.add_handler(CommandHandler("baotrixong", cmd_maintenance_done))
    application.add_handler(CommandHandler("admin", cmd_admin))
    application.add_handler(CommandHandler("channels", cmd_channels))
    application.add_handler(CommandHandler("addchannel", cmd_addchannel))
    application.add_handler(CommandHandler("editchannel", cmd_editchannel))
    application.add_handler(CommandHandler("delchannel", cmd_delchannel))
    application.add_handler(CommandHandler("withdrawals", cmd_withdrawals))
    application.add_handler(CommandHandler("approve", cmd_approve))
    application.add_handler(CommandHandler("reject", cmd_reject))
    application.add_handler(CommandHandler("addcode", cmd_addcode))
    application.add_handler(CommandHandler("codes", cmd_codes))
    application.add_handler(CommandHandler("addtask", cmd_addtask))
    application.add_handler(CommandHandler("deltask", cmd_deltask))
    application.add_handler(CommandHandler("tasks", cmd_tasks_admin))
    application.add_handler(CommandHandler("users", cmd_users))
    application.add_handler(CommandHandler("user", cmd_user))
    application.add_handler(CommandHandler("ban", cmd_ban))
    application.add_handler(CommandHandler("unban", cmd_unban))
    application.add_handler(CommandHandler("addbalance", cmd_addbalance))
    application.add_handler(CommandHandler("broadcast", cmd_broadcast))
    application.add_handler(CommandHandler("fraud", cmd_fraud))
    application.add_handler(CommandHandler("fraudips", cmd_fraudips))

    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info(f"Bot {config.BOT_NAME} đang chạy...")
    application.run_polling()


if __name__ == "__main__":
    main()
