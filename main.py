"""
BOT TUYỂN THÀNH VIÊN KÊNH/NHÓM - MAIN
Chức năng:
- Bắt người dùng tham gia các kênh/nhóm trước khi dùng
- Menu đầy đủ: Tài Khoản, Điểm Danh, Giới Thiệu, Nhiệm Vụ, Link Game, Rút Tiền, Thống Kê, Hỗ Trợ, Top mời
"""

import logging
from datetime import datetime
from urllib.parse import quote
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    filters, ContextTypes
)

import config
import database

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


# ============================================================
# KIỂM TRA THÀNH VIÊN KÊNH/NHÓM (FORCE JOIN)
# ============================================================

async def check_membership(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    """Kiểm tra xem user đã tham gia tất cả các kênh/nhóm chưa."""
    not_joined = []
    for ch in config.CHANNELS:
        try:
            # Sử dụng chat_id (nếu là số) hoặc username
            chat_id = ch.get("chat_id") or f"@{ch['username']}"
            member = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                not_joined.append(ch)
        except Exception as e:
            logger.warning(f"Không thể kiểm tra kênh {ch['name']}: {e}")
            not_joined.append(ch)
    return len(not_joined) == 0


async def send_join_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gửi thông báo yêu cầu tham gia các kênh/nhóm."""
    text = (
        f"🎁 <b>CHÀO MỪNG ĐẾN VỚI {config.BOT_NAME}</b>\n\n"
        f"Vui lòng tham gia các kênh/nhóm bên dưới. Sau đó bấm \"<b>Xác Minh</b>\".\n\n"
        f"👇 <b>Danh sách kênh/nhóm cần tham gia:</b>\n"
    )
    for i, ch in enumerate(config.CHANNELS, 1):
        text += f"{i}. <a href=\"{ch['link']}\">{ch['name']}</a>\n"

    keyboard = []
    row = []
    for i, ch in enumerate(config.CHANNELS):
        row.append(InlineKeyboardButton(f"🔗 {ch['name']}", url=ch["link"]))
        if (i + 1) % 2 == 0:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("✅ Xác Minh", callback_data="verify")])

    reply_markup = InlineKeyboardMarkup(keyboard)

    if update.callback_query:
        await update.callback_query.message.edit_text(text, reply_markup=reply_markup, parse_mode="HTML")
    elif update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="HTML")


# ============================================================
# MENU CHÍNH (REPLY KEYBOARD)
# ============================================================

def main_menu_keyboard():
    keyboard = [
        [KeyboardButton("💎 Tài Khoản")],
        [KeyboardButton("🛏 Điểm Danh"), KeyboardButton("🤝 Giới Thiệu")],
        [KeyboardButton("✉️ Nhiệm Vụ"), KeyboardButton("🔗 Link Game")],
        [KeyboardButton("💸 Rút Tiền"), KeyboardButton("📊 Thống Kê")],
        [KeyboardButton("🆘 Hỗ Trợ"), KeyboardButton("🏆 Top mời")],
        [KeyboardButton("🔐 Xác Minh Thiết Bị")],
        [KeyboardButton("💡 Menu")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, welcome: bool = False):
    text = (
        f"🎁 <b>CHÀO MỪNG ĐẾN VỚI {config.BOT_NAME}</b>\n\n"
        f"✅ Bạn đã xác minh thành công!\n"
        f"Bạn có thể sử dụng các chức năng bên dưới.\n\n"
        f"💡 <b>Gợi ý:</b> Điểm danh hàng ngày, hoàn thành nhiệm vụ và giới thiệu bạn bè để nhận điểm thưởng!"
    ) if welcome else "💡 <b>MENU CHÍNH</b>\n\nChọn chức năng bên dưới:"

    await update.effective_message.reply_text(text, reply_markup=main_menu_keyboard(), parse_mode="HTML")


# ============================================================
# CÁC CHỨC NĂNG
# ============================================================

async def cmd_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("❌ Tài khoản không tồn tại. Vui lòng /start lại.")
        return
    ref_count = database.get_referral_count(user["user_id"])
    joined_date = datetime.fromtimestamp(user["joined_at"]).strftime("%d/%m/%Y")
    text = (
        f"💎 <b>THÔNG TIN TÀI KHOẢN</b>\n\n"
        f"👤 Tên: {user['full_name']}\n"
        f"🆔 ID: <code>{user['user_id']}</code>\n"
        f"💰 Số dư: <b>{user['balance']:,} điểm</b>\n"
        f"👥 Số người giới thiệu: <b>{ref_count}</b>\n"
        f"📅 Ngày tham gia: {joined_date}\n\n"
        f"💡 Điểm danh hàng ngày +{config.DAILY_REWARD} điểm!"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    success, msg = database.do_daily(update.effective_user.id)
    await update.message.reply_text(msg)


async def cmd_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ref_link = f"https://t.me/{config.BOT_USERNAME}?start={user.id}"
    count = database.get_referral_count(user.id)
    text = (
        f"🤝 <b>CHƯƠNG TRÌNH GIỚI THIỆU</b>\n\n"
        f"Mời mỗi người bạn tham gia, bạn nhận <b>+{config.REFERRAL_REWARD} điểm</b>!\n\n"
        f"🔗 <b>Link giới thiệu của bạn:</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"👥 Số người đã mời: <b>{count}</b>\n\n"
        f"💡 Chia sẻ link của bạn để mọi người cùng tham gia nhé!"
    )
    keyboard = [[InlineKeyboardButton("📤 Chia sẻ link", url=f"https://t.me/share/url?url={ref_link}")]]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")


async def cmd_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tasks = database.get_tasks()
    if not tasks:
        await update.message.reply_text("📋 Hiện chưa có nhiệm vụ nào. Vui lòng quay lại sau!")
        return
    text = "✉️ <b>DANH SÁCH NHIỆM VỤ</b>\n\n"
    keyboard = []
    for t in tasks:
        done = database.has_completed_task(update.effective_user.id, t["id"])
        status = "✅ Đã hoàn thành" if done else "⏳ Chưa hoàn thành"
        text += f"📌 <b>{t['title']}</b>\n"
        text += f"   💰 Phần thưởng: +{t['reward']} điểm\n"
        text += f"   Trạng thái: {status}\n\n"
        if not done:
            keyboard.append([
                InlineKeyboardButton(f"📌 {t['title']} (+{t['reward']})", url=t["link"]),
                InlineKeyboardButton("✅ Hoàn thành", callback_data=f"task_{t['id']}")
            ])
    text += "💡 Nhấn nút để tham gia nhiệm vụ, sau đó bấm \"Hoàn thành\" để nhận thưởng."
    if keyboard:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    else:
        await update.message.reply_text(text, parse_mode="HTML")


async def cmd_game_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        f"🔗 <b>LINK GAME</b>\n\n"
        f"🎮 Truy cập game tại đây:\n"
        f"<a href=\"{config.GAME_LINK}\">{config.GAME_LINK}</a>"
    )
    keyboard = [[InlineKeyboardButton("🎮 Vào Game Ngay", url=config.GAME_LINK)]]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")


async def cmd_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    balance = user["balance"] if user else 0
    text = (
        f"💸 <b>RÚT TIỀN</b>\n\n"
        f"💰 Số dư hiện tại: <b>{balance:,} điểm</b>\n"
        f"📉 Số điểm tối thiểu để rút: <b>{config.MIN_WITHDRAW:,} điểm</b>\n\n"
        f"💡 Vui lòng nhập số điểm muốn rút (chỉ nhập số):"
    )
    await update.message.reply_text(text, parse_mode="HTML")
    context.user_data["awaiting_withdraw"] = True


async def handle_withdraw_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting_withdraw"):
        return False
    context.user_data["awaiting_withdraw"] = False
    try:
        amount = int(update.message.text)
    except ValueError:
        await update.message.reply_text("❌ Vui lòng nhập số hợp lệ!")
        return True
    user = database.get_user(update.effective_user.id)
    if amount < config.MIN_WITHDRAW:
        await update.message.reply_text(f"❌ Số điểm tối thiểu để rút là {config.MIN_WITHDRAW:,} điểm!")
        return True
    if amount > user["balance"]:
        await update.message.reply_text("❌ Số điểm yêu cầu lớn hơn số dư!")
        return True
    database.update_balance(update.effective_user.id, -amount)
    database.create_withdrawal(update.effective_user.id, amount)
    text = (
        f"✅ <b>YÊU CẦU RÚT TIỀN ĐÃ GỬI</b>\n\n"
        f"💰 Số tiền: <b>{amount:,} điểm</b>\n"
        f"📊 Số dư còn lại: <b>{user['balance'] - amount:,} điểm</b>\n\n"
        f"⏳ Admin sẽ xử lý yêu cầu của bạn trong thời gian sớm nhất.\n"
        f"{config.WITHDRAW_INFO}"
    )
    await update.message.reply_text(text, parse_mode="HTML")
    return True


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = database.get_user(update.effective_user.id)
    total = database.get_total_users()
    ref_count = database.get_referral_count(user["user_id"])
    text = (
        f"📊 <b>THỐNG KÊ</b>\n\n"
        f"🌐 Tổng thành viên bot: <b>{total:,}</b>\n"
        f"💰 Số dư của bạn: <b>{user['balance']:,} điểm</b>\n"
        f"👥 Người bạn đã mời: <b>{ref_count}</b>\n"
        f"🏆 Vị trí của bạn trong bảng xếp hạng giới thiệu!"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        f"🆘 <b>HỖ TRỢ</b>\n\n"
        f"Nếu bạn có bất kỳ thắc mắc nào, vui lòng liên hệ:\n\n"
        f"{config.SUPPORT_INFO}\n\n"
        f"⏰ Thời gian phản hồi: 8h00 - 22h00 hàng ngày"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_top_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    top = database.get_top_referrals(10)
    if not top:
        await update.message.reply_text("🏆 Chưa có ai trong bảng xếp hạng. Hãy là người đầu tiên!")
        return
    text = "🏆 <b>BẢNG XẾP HẠNG GIỚI THIỆU</b>\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, item in enumerate(top):
        medal = medals[i] if i < 3 else f"{i+1}."
        text += f"{medal} {item['name']} - <b>{item['count']}</b> người\n"
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_verify_device(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Tạo liên kết web thông thường cho bài xác minh phép tính."""
    user = database.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("❌ Vui lòng gửi /start trước khi xác minh.")
        return
    if user.get("verified_at"):
        verified = datetime.fromtimestamp(user["verified_at"]).strftime("%d/%m/%Y %H:%M")
        await update.message.reply_text(
            f"✅ Tài khoản của bạn đã xác minh lúc {verified}.\n"
            "Lưu ý: phép tính kiểm tra tương tác của người dùng, không tự chứng minh tài khoản có phải clone hay không."
        )
        return

    token = database.create_verification_token(update.effective_user.id)
    verify_url = f"{config.WEBAPP_URL.rstrip('/')}/verify?token={quote(token, safe='')}"
    text = (
        "🔐 <b>XÁC MINH THIẾT BỊ</b>\n\n"
        "Mở trang web và trả lời phép tính để xác minh. Liên kết chỉ dùng một lần và hết hạn sau 15 phút.\n\n"
        "Bài tính giúp lọc thao tác tự động; nó không thể kết luận tài khoản là clone. Nếu chọn ghi nhận IP trên trang web, IP trùng chỉ là dấu hiệu cần xem xét, không phải bằng chứng chắc chắn."
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            "🌐 Mở trang xác minh",
            url=verify_url
        )]
    ])
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


# ============================================================
# HÀM HỖ TRỢ ADMIN + CHỐNG ĐA NICK
# ============================================================

def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


async def notify_admins(context: ContextTypes.DEFAULT_TYPE, text: str):
    """Gửi cảnh báo đến tất cả admin."""
    for aid in config.ADMIN_IDS:
        try:
            await context.bot.send_message(aid, text, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Không thể gửi thông báo cho admin {aid}: {e}")


# ============================================================
# LỆNH ADMIN
# ============================================================

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Bạn không có quyền sử dụng lệnh này.")
        return
    total = database.get_total_users()
    pending = len(database.get_pending_withdrawals())
    text = (
        f"🛡️ <b>BẢNG ĐIỀU KHIỂN ADMIN</b>\n\n"
        f"👥 Tổng thành viên: <b>{total:,}</b>\n"
        f"💸 Yêu cầu rút tiền chờ duyệt: <b>{pending}</b>\n\n"
        f"📋 <b>Danh sách lệnh:</b>\n"
        f"<code>/withdrawals</code> - Xem yêu cầu rút tiền\n"
        f"<code>/approve &lt;id&gt;</code> - Duyệt rút tiền\n"
        f"<code>/reject &lt;id&gt;</code> - Từ chối rút tiền\n"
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
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_withdrawals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    rows = database.get_pending_withdrawals()
    if not rows:
        await update.message.reply_text("✅ Không có yêu cầu rút tiền nào đang chờ.")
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
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /approve <id>")
        return
    try:
        wid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID không hợp lệ.")
        return
    w = database.get_withdrawal(wid)
    if not w:
        await update.message.reply_text("❌ Không tìm thấy yêu cầu này.")
        return
    database.update_withdrawal_status(wid, "approved")
    await update.message.reply_text(f"✅ Đã duyệt yêu cầu rút tiền #{wid}")
    try:
        await context.bot.send_message(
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
        await update.message.reply_text("❌ Sử dụng: /reject <id>")
        return
    try:
        wid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID không hợp lệ.")
        return
    w = database.get_withdrawal(wid)
    if not w:
        await update.message.reply_text("❌ Không tìm thấy yêu cầu này.")
        return
    # Hoàn tiền cho user
    database.update_withdrawal_status(wid, "rejected")
    database.update_balance(w["user_id"], w["amount"])
    await update.message.reply_text(f"❌ Đã từ chối #{wid} và hoàn lại {w['amount']:,} điểm")
    try:
        await context.bot.send_message(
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
        await update.message.reply_text("❌ Sử dụng: /addtask <tiền thưởng> | <tiêu đề> | <link>")
        return
    parts = " ".join(context.args).split("|")
    if len(parts) < 3:
        await update.message.reply_text("❌ Sai định dạng. Ví dụ: /addtask 200 | Tham gia kênh X | https://t.me/x")
        return
    try:
        reward = int(parts[0].strip())
    except ValueError:
        await update.message.reply_text("❌ Tiền thưởng phải là số.")
        return
    title = parts[1].strip()
    link = parts[2].strip()
    tid = database.add_task(title, reward, link)
    await update.message.reply_text(f"✅ Đã thêm nhiệm vụ #{tid}: {title} (+{reward} điểm)")


async def cmd_deltask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /deltask <id>")
        return
    try:
        tid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID không hợp lệ.")
        return
    if database.delete_task(tid):
        await update.message.reply_text(f"✅ Đã xóa nhiệm vụ #{tid}")
    else:
        await update.message.reply_text("❌ Không tìm thấy nhiệm vụ này.")


async def cmd_tasks_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    tasks = database.get_tasks()
    if not tasks:
        await update.message.reply_text("📋 Chưa có nhiệm vụ nào.")
        return
    text = "📋 <b>DANH SÁCH NHIỆM VỤ</b>\n\n"
    for t in tasks:
        text += f"#{t['id']} | {t['title']} | +{t['reward']} điểm\n{t['link']}\n\n"
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    users = database.get_all_users(100)
    if not users:
        await update.message.reply_text("❌ Chưa có user nào.")
        return
    text = "👥 <b>DANH SÁCH USER (100 gần nhất)</b>\n\n"
    for u in users:
        banned = " 🚫BANNED" if database.is_banned(u["user_id"]) else ""
        text += f"🆔 <code>{u['user_id']}</code> | {u['full_name']} | 💰{u['balance']:,}{banned}\n"
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /user <id|tên>")
        return
    query = " ".join(context.args)
    users = database.search_user(query)
    if not users:
        await update.message.reply_text("❌ Không tìm thấy user.")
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
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /ban <id> [lý do]")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID phải là số.")
        return
    reason = " ".join(context.args[1:]) if len(context.args) > 1 else "Không có lý do"
    if database.ban_user(uid, reason):
        await update.message.reply_text(f"🚫 Đã cấm user {uid}. Lý do: {reason}")
    else:
        await update.message.reply_text("⚠️ User này đã bị cấm trước đó.")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /unban <id>")
        return
    try:
        uid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID phải là số.")
        return
    if database.unban_user(uid):
        await update.message.reply_text(f"✅ Đã bỏ cấm user {uid}")
    else:
        await update.message.reply_text("❌ User này không bị cấm.")


async def cmd_addbalance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 2:
        await update.message.reply_text("❌ Sử dụng: /addbalance <id> <số điểm> (âm để trừ)")
        return
    try:
        uid = int(context.args[0])
        amount = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ ID và số điểm phải là số.")
        return
    database.update_balance(uid, amount)
    await update.message.reply_text(
        f"✅ Đã {'cộng' if amount >= 0 else 'trừ'} {abs(amount):,} điểm cho user {uid}"
    )


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ Sử dụng: /broadcast <nội dung>")
        return
    message = " ".join(context.args)
    users = database.get_all_users(100000)
    sent = 0
    failed = 0
    for u in users:
        if database.is_banned(u["user_id"]):
            continue
        try:
            await context.bot.send_message(u["user_id"], message, parse_mode="HTML")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"📢 Đã gửi: {sent} | Thất bại: {failed}")


async def cmd_fraud(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    # Cùng tên
    same_name = database.detect_same_name_users()
    # Nghi vấn referral ảo (>=5 người)
    suspicious = database.detect_suspicious_referrals()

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

    text += (
        "\n💡 <b>Lưu ý:</b> Dữ liệu cùng tên/giới thiệu chỉ dùng để rà soát; bài tính không phát hiện clone. "
        "IP trùng (nếu người dùng tự chọn ghi nhận) cũng có thể do cùng Wi‑Fi hoặc mạng di động."
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_fraudips(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    rows = database.detect_same_ip_users()
    text = "🌐 <b>USER DÙNG CHUNG IP</b>\n\n"
    if not rows:
        text += "✅ Không phát hiện user nào dùng chung IP.\n\n"
        text += (
            "💡 Người dùng chỉ được ghi nhận IP nếu họ chủ động chọn ô đồng ý trên trang xác minh web.\n"
            "IP trùng là tín hiệu tham khảo, không đủ để kết luận tài khoản clone."
        )
    else:
        for r in rows[:50]:
            text += f"🌐 IP <code>{r['ip']}</code> có {r['cnt']} nick: {r['users']}\n"
    await update.message.reply_text(text, parse_mode="HTML")


# ============================================================
# HANDLERS CHÍNH
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    # Kiểm tra user bị cấm
    if database.is_banned(user.id):
        await update.message.reply_text("🚫 Tài khoản của bạn đã bị cấm. Vui lòng liên hệ admin.")
        return

    # Xử lý referral
    invited_by = None
    if context.args:
        try:
            invited_by = int(context.args[0])
            if invited_by == user.id:
                invited_by = None
        except ValueError:
            pass

    # Thêm user vào DB
    added = database.add_user(user.id, user.username, user.full_name, invited_by)

    if added and invited_by:
        # KIỂM TRA TỰ GIỚI THIỆU (chống đa nick)
        if database.check_self_referral(user.id, invited_by):
            database.log_fraud(user.id, f"Tự giới thiệu - cùng tên với người giới thiệu {invited_by}")
            database.log_fraud(invited_by, f"Giới thiệu nick trùng tên {user.id}")
            await notify_admins(
                context,
                f"🚨 <b>PHÁT HIỆN TỰ GIỚI THIỆU (NGHI VẤN ĐA NICK)</b>\n\n"
                f"👤 Người mới: <b>{user.full_name}</b> (<code>{user.id}</code>)\n"
                f"👤 Người giới thiệu: <code>{invited_by}</code>\n"
                f"⚠️ Cùng tên → nghi vấn 1 máy dùng nhiều nick!"
            )
        else:
            # Thưởng cho người giới thiệu
            database.update_balance(invited_by, config.REFERRAL_REWARD)
            try:
                await context.bot.send_message(
                    invited_by,
                    f"🎉 Bạn đã giới thiệu thành công <b>{user.full_name}</b>!\n"
                    f"💰 Nhận <b>+{config.REFERRAL_REWARD} điểm</b> thưởng!",
                    parse_mode="HTML"
                )
            except Exception:
                pass

    # Kiểm tra thành viên
    is_member = await check_membership(update, context, user.id)
    if not is_member:
        await send_join_message(update, context)
    else:
        await show_main_menu(update, context, welcome=True)


async def verify_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    is_member = await check_membership(update, context, user.id)
    if is_member:
        await query.edit_message_text(
            "✅ <b>XÁC MINH THÀNH CÔNG!</b>\n\nChào mừng bạn đến với "
            f"<b>{config.BOT_NAME}</b>! Sử dụng menu bên dưới để bắt đầu.",
            parse_mode="HTML"
        )
        await show_main_menu(update, context)
    else:
        await query.answer("❌ Bạn chưa tham gia hết các kênh/nhóm!", show_alert=True)
        await send_join_message(update, context)


async def task_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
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


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    # Kiểm tra user bị cấm
    if database.is_banned(user_id):
        await update.message.reply_text("🚫 Tài khoản của bạn đã bị cấm. Vui lòng liên hệ admin.")
        return

    # Xử lý rút tiền trước
    if await handle_withdraw_amount(update, context):
        return

    text = update.message.text

    # Kiểm tra thành viên
    is_member = await check_membership(update, context, user_id)
    if not is_member:
        await send_join_message(update, context)
        return

    handlers = {
        "💎 Tài Khoản": cmd_account,
        "🛏 Điểm Danh": cmd_daily,
        "🤝 Giới Thiệu": cmd_referral,
        "✉️ Nhiệm Vụ": cmd_tasks,
        "🔗 Link Game": cmd_game_link,
        "💸 Rút Tiền": cmd_withdraw,
        "📊 Thống Kê": cmd_stats,
        "🆘 Hỗ Trợ": cmd_support,
        "🏆 Top mời": cmd_top_referrals,
        "🔐 Xác Minh Thiết Bị": cmd_verify_device,
        "💡 Menu": lambda u, c: show_main_menu(u, c),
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
    database.init_db()
    application = Application.builder().token(config.BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("verify", cmd_verify_device))
    application.add_handler(CallbackQueryHandler(verify_callback, pattern="^verify$"))
    application.add_handler(CallbackQueryHandler(task_callback, pattern="^task_"))

    # Lệnh Admin
    application.add_handler(CommandHandler("admin", cmd_admin))
    application.add_handler(CommandHandler("withdrawals", cmd_withdrawals))
    application.add_handler(CommandHandler("approve", cmd_approve))
    application.add_handler(CommandHandler("reject", cmd_reject))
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
