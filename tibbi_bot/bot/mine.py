"""Müştərinin öz qeydiyyatları: baxış, məlumatın dəyişdirilməsi, qeydiyyatın ləğvi."""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .. import catalog, config, db
from ..i18n import CANCEL_LIST_TEXTS, CANCEL_TEXTS, MY_TEXTS, REFUND_TEXTS, REG_TEXTS, status_text
from . import waitlist
from .common import ADMIN_CHAT_ID, back_to_menu, main_menu, now_iso, user_lang
from .payment import send_refund_request
from .registration import normalize_phone

EDITABLE = ("full_name", "phone", "workplace", "specialty")
EDIT_LIMITS = {"full_name": 80, "workplace": 120, "specialty": 80}


def my_active_regs(uid: int) -> list[dict]:
    return [r for r in db.user_regs(uid, config.ACTIVE_STATUSES) if r["training_id"] in catalog.TRAININGS_BY_ID]


def reg_details(reg: dict, lang: str) -> str:
    return MY_TEXTS[lang]["details"].format(
        ad=reg["training_name"], baslama=catalog.TRAININGS_BY_ID[reg["training_id"]]["baslama"],
        full_name=reg["full_name"], phone=reg["phone"], workplace=reg.get("workplace") or "—",
        specialty=reg.get("specialty") or "—", status=status_text(reg["status"], lang))


def reg_keyboard(reg: dict, lang: str) -> InlineKeyboardMarkup:
    m, rows = MY_TEXTS[lang], []
    if reg["status"] != "ləğv tələbi":
        rows += [[InlineKeyboardButton(f"✏️ {m['fields'][f]}", callback_data=f"ed:{f}:{reg['id']}")] for f in EDITABLE]
        rows.append([InlineKeyboardButton(m["cancel"], callback_data=f"ct:{reg['training_id']}")])
    rows.append([InlineKeyboardButton(m["back"], callback_data="mylist")])
    return InlineKeyboardMarkup(rows)


def _list_keyboard(regs: list[dict], prefix: str, key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        f"{r['training_name']} ({catalog.TRAININGS_BY_ID[r['training_id']]['baslama']})", callback_data=f"{prefix}:{r[key]}")]
        for r in regs])


# ---------- Mənim qeydiyyatlarım ----------
async def show_my_regs(message, uid: int, lang: str):
    regs = my_active_regs(uid)
    if not regs:
        return await message.reply_text(MY_TEXTS[lang]["none"], reply_markup=main_menu(lang))
    await message.reply_text(MY_TEXTS[lang]["title"], reply_markup=_list_keyboard(regs, "my", "id"))


async def on_my_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    regs = my_active_regs(update.effective_user.id)
    if not regs:
        return await query.edit_message_text(MY_TEXTS[lang]["none"])
    await query.edit_message_text(MY_TEXTS[lang]["title"], reply_markup=_list_keyboard(regs, "my", "id"))


async def on_my_reg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    reg = db.get_registration(query.data.split(":", 1)[1])
    if not reg or reg["telegram_user_id"] != update.effective_user.id or reg["status"] not in config.ACTIVE_STATUSES:
        return await query.edit_message_text(MY_TEXTS[lang]["not_found"])
    await query.edit_message_text(reg_details(reg, lang), reply_markup=reg_keyboard(reg, lang))


async def on_edit_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    _, field, reg_id = query.data.split(":", 2)
    reg, m = db.get_registration(reg_id), MY_TEXTS[lang]
    if not reg or reg["telegram_user_id"] != update.effective_user.id or reg["status"] not in config.ACTIVE_STATUSES:
        return await query.message.reply_text(m["not_found"])
    if reg["status"] == "ləğv tələbi":
        return await query.message.reply_text(m["locked"])
    context.user_data["edit"] = {"reg_id": reg_id, "field": field}
    await query.message.reply_text(m["ask_new"].format(field=m["fields"][field]))


async def handle_edit_input(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, lang: str):
    """Müştərinin yeni dəyərini yoxlayır və saxlayır; komandaya bildiriş göndərir."""
    edit, m = context.user_data.pop("edit"), MY_TEXTS[lang]
    reg = db.get_registration(edit["reg_id"])
    if not reg or reg["telegram_user_id"] != update.effective_user.id or reg["status"] not in config.ACTIVE_STATUSES:
        return await update.message.reply_text(m["not_found"], reply_markup=main_menu(lang))
    if reg["status"] == "ləğv tələbi":
        return await update.message.reply_text(m["locked"], reply_markup=main_menu(lang))

    field = edit["field"]
    if field == "phone":
        value, error = normalize_phone(text), REG_TEXTS[lang]["bad_phone"]
    elif field == "full_name":
        value, error = (text if 2 <= len(text.split()) and len(text) <= 80 else None), REG_TEXTS[lang]["bad_name"]
    else:
        value, error = (text[:EDIT_LIMITS[field]] or None), m["ask_new"].format(field=m["fields"][field])
    if not value:
        context.user_data["edit"] = edit                    # yenidən soruş
        return await update.message.reply_text(error)

    db.update_registration(reg["id"], **{field: value})
    if ADMIN_CHAT_ID is not None:
        await context.bot.send_message(
            ADMIN_CHAT_ID, f"MƏLUMAT DƏYİŞDİ\nTəlim: {reg['training_name']}\n{MY_TEXTS['az']['fields'][field]}: "
                           f"{reg.get(field) or '—'} → {value}\n\n#chat{reg['chat_id']}")
    reg = db.get_registration(reg["id"])
    await update.message.reply_text(m["saved"], reply_markup=main_menu(lang))
    await update.message.reply_text(reg_details(reg, lang), reply_markup=reg_keyboard(reg, lang))


# ---------- Qeydiyyatın ləğvi ----------
async def show_cancel_list(message, user_id: int, lang: str):
    """Ləğv edilə bilən qeydiyyatları düymə kimi göstərir."""
    ask, none = CANCEL_LIST_TEXTS[lang]
    regs = [r for r in my_active_regs(user_id) if r["status"] != "ləğv tələbi"]
    if not regs:
        return await message.reply_text(none, reply_markup=main_menu(lang))
    await message.reply_text(ask, reply_markup=_list_keyboard(regs, "ct", "training_id"))


async def on_cancel_training(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Qeydiyyatın məlumatlarını və ləğv şərtlərini göstərir, təsdiq soruşur."""
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    t, training_id = CANCEL_TEXTS[lang], query.data.split(":", 1)[1]
    reg = next((r for r in db.active_registrations(training_id)
                if r["telegram_user_id"] == update.effective_user.id), None)
    if not reg or training_id not in catalog.TRAININGS_BY_ID:
        return await back_to_menu(query, lang, t["no_registration"])
    training = catalog.TRAININGS_BY_ID[training_id]
    terms = catalog.parse_fields(catalog.md_trainings[training_id]["body"]).get(config.LABELS["terms"], "—")
    text = t["details"].format(ad=training["ad"], baslama=training["baslama"], name=reg["full_name"],
                               phone=reg["phone"], status=status_text(reg["status"], lang), terms=terms)
    buttons = [[InlineKeyboardButton(t["yes"], callback_data=f"cy:{reg['id']}")],
               [InlineKeyboardButton(t["no"], callback_data="cn")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))


async def on_cancel_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ödənişsiz qeydiyyat dərhal bağlanır; ödənişli qeydiyyat üçün komandaya ləğv tələbi gedir."""
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    t, reg_id = CANCEL_TEXTS[lang], query.data.split(":", 1)[1]
    reg = db.get_registration(reg_id)
    if not reg or reg["telegram_user_id"] != update.effective_user.id or reg["status"] not in config.ACTIVE_STATUSES:
        return await back_to_menu(query, lang, t["not_found"])
    if reg["status"] == "ləğv tələbi":
        return await back_to_menu(query, lang, REFUND_TEXTS[lang]["in_review"])
    if reg["status"] in config.UNPAID_STATUSES:
        db.update_registration(reg_id, status="ləğv edildi", cancelled_at=now_iso())
        await back_to_menu(query, lang, t["done"])
        return await waitlist.offer_free_seats(context.bot, reg["training_id"])   # boşalan yer növbəyə
    db.update_registration(reg_id, status="ləğv tələbi", previous_status=reg["status"], cancelled_at=now_iso())
    await send_refund_request(context, reg)
    await back_to_menu(query, lang, t["requested"])


async def on_cancel_keep(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    await back_to_menu(query, lang, CANCEL_TEXTS[lang]["kept"])
