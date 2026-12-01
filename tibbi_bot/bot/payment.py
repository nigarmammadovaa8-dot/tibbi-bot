"""Ödəniş: təlimat, çekin qəbulu, komanda qrupunda təsdiq/rədd, ödənişli ləğv və geri ödəniş."""
from datetime import date

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .. import catalog, config, db
from ..i18n import MENU_HINT, PAY_TEXTS, REFUND_TEXTS
from .common import ADMIN_CHAT_ID, main_menu, now_iso, training_card, user_lang
from .waitlist import offer_free_seats


async def send_payment_instructions(message, training: dict, lang: str):
    await message.reply_text(PAY_TEXTS[lang]["instructions"].format(price=training["qiymet_azn"], ad=training["ad"]))


async def accept_receipt(message, context, reg: dict, file_id: str, lang: str):
    """Çeki Supabase-in gizli saxlama yerinə yazır, statusu dəyişir və komanda qrupuna göndərir."""
    data = await (await context.bot.get_file(file_id)).download_as_bytearray()
    storage_path = f"{reg['id']}/{now_iso().replace(':', '')}.jpg"
    db.sb.storage.from_("receipts").upload(storage_path, bytes(data), {"content-type": "image/jpeg"})
    db.update_registration(reg["id"], status="çek göndərdi", receipt_path=storage_path, receipt_at=now_iso())

    training = catalog.TRAININGS_BY_ID[reg["training_id"]]
    caption = (f"ÇEK YOXLANMALIDIR\nMüştəri: {reg['full_name']}\nTelefon: {reg['phone']}\n"
               f"Təlim: {reg['training_name']}\nQiymət: {training['qiymet_azn']} AZN\n\n#chat{reg['chat_id']}")
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton("✓ Təsdiq", callback_data=f"pa:{reg['id']}"),
                                     InlineKeyboardButton("✗ Rədd", callback_data=f"pr:{reg['id']}")]])
    if ADMIN_CHAT_ID is not None:
        await context.bot.send_photo(ADMIN_CHAT_ID, file_id, caption=caption[:1024], reply_markup=buttons)
    await message.reply_text(PAY_TEXTS[lang]["received"])


async def on_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Müştəri şəkil göndərəndə."""
    lang, msg = user_lang(update), update.message
    t = PAY_TEXTS[lang]
    file_id = msg.photo[-1].file_id if msg.photo else msg.document.file_id
    pending = db.user_regs(update.effective_user.id, config.AWAITING_PAYMENT)
    if not pending:
        in_review = db.user_regs(update.effective_user.id, {"çek göndərdi"})
        return await msg.reply_text(t["in_review"] if in_review else t["no_pending"])
    if len(pending) == 1:
        return await accept_receipt(msg, context, pending[0], file_id, lang)
    context.user_data["receipt_file_id"] = file_id
    buttons = [[InlineKeyboardButton(r["training_name"], callback_data=f"rcpt:{r['id']}")] for r in pending]
    await msg.reply_text(t["which"], reply_markup=InlineKeyboardMarkup(buttons))


async def on_receipt_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bir neçə qeydiyyat olanda çekin hansı təlimə aid olduğunu seçmək."""
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    reg = db.get_registration(query.data.split(":", 1)[1])
    file_id = context.user_data.pop("receipt_file_id", None)
    if (not reg or not file_id or reg["telegram_user_id"] != update.effective_user.id
            or reg["status"] not in config.AWAITING_PAYMENT):
        return await query.edit_message_text(PAY_TEXTS[lang]["not_found"])
    await query.edit_message_text(reg["training_name"])
    await accept_receipt(query.message, context, reg, file_id, lang)


async def send_info_pack(context, reg: dict, lang: str):
    """Ödəniş təsdiqlənəndən sonra: təsdiq, təlim kartı, ümumi qaydalar, menyu."""
    from ..translation import general_rules
    chat_id, training_id = reg["chat_id"], reg["training_id"]
    await context.bot.send_message(chat_id, PAY_TEXTS[lang]["approved"])
    await context.bot.send_message(chat_id, training_card(training_id, lang), parse_mode="HTML")
    rules = catalog.parse_fields(catalog.md_trainings[training_id]["body"]).get(config.CONDUCT_LABEL)
    if rules:
        await context.bot.send_message(chat_id, general_rules(lang, rules))
    await context.bot.send_message(chat_id, MENU_HINT[lang], reply_markup=main_menu(lang))


async def on_payment_decision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Komanda qrupunda ✓ Təsdiq / ✗ Rədd (insan təsdiqi)."""
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    action, reg_id = query.data.split(":", 1)
    reg = db.get_registration(reg_id)
    if not reg or reg["status"] != "çek göndərdi":
        return await query.answer("Bu çek artıq işlənib.", show_alert=True)
    await query.answer()

    admin, lang, now = update.effective_user.full_name, reg.get("language", "az"), now_iso()
    if action == "pa":
        db.update_registration(reg_id, status="ödəniş təsdiqləndi", reviewed_by=admin, reviewed_at=now)
        await send_info_pack(context, reg, lang)
        db.update_registration(reg_id, status="məlumat göndərildi", info_sent_at=now)
        verdict = f"✓ Təsdiqləndi — {admin}"
    else:
        db.update_registration(reg_id, status="çek rədd edildi", reviewed_by=admin, reviewed_at=now)
        await context.bot.send_message(reg["chat_id"], PAY_TEXTS[lang]["rejected"])
        verdict = f"✗ Rədd edildi — {admin}"
    await query.edit_message_caption(caption=f"{query.message.caption}\n\n{verdict}"[:1024], reply_markup=None)


async def send_refund_request(context, reg: dict):
    """Ödənişli ləğv tələbini komanda qrupuna göndərir."""
    if ADMIN_CHAT_ID is None:
        db.log_handoff(f"Ləğv tələbi: {reg['training_name']}", "ödənişli qeydiyyatın ləğvi")
        return
    training = catalog.TRAININGS_BY_ID[reg["training_id"]]
    days_left = (date.fromisoformat(training["baslama"][:10]) - date.today()).days
    text = (f"LƏĞV TƏLƏBİ (ödənişli)\nMüştəri: {reg['full_name']}\nTelefon: {reg['phone']}\n"
            f"Təlim: {reg['training_name']}\nBaşlama: {training['baslama']}\nTəlimə qalan gün: {days_left}\n"
            f"Məbləğ: {training['qiymet_azn']} AZN\nƏvvəlki status: {reg['status']}\n\n#chat{reg['chat_id']}")
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton("✓ Ləğvi təsdiqlə", callback_data=f"ca:{reg['id']}"),
                                     InlineKeyboardButton("✗ Rədd et", callback_data=f"cr:{reg['id']}")]])
    await context.bot.send_message(ADMIN_CHAT_ID, text, reply_markup=buttons)


async def on_refund_decision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Komanda qrupunda: Ləğvi təsdiqlə / Rədd et / 💸 Geri ödənildi."""
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    action, reg_id = query.data.split(":", 1)
    reg = db.get_registration(reg_id)
    expected = {"ca": "ləğv tələbi", "cr": "ləğv tələbi", "rf": "ləğv təsdiqləndi"}[action]
    if not reg or reg["status"] != expected:
        return await query.answer("Bu tələb artıq işlənib.", show_alert=True)
    await query.answer()

    admin, lang = update.effective_user.full_name, reg.get("language", "az")
    t, now, markup = REFUND_TEXTS[lang], now_iso(), None
    if action == "ca":
        db.update_registration(reg_id, status="ləğv təsdiqləndi", reviewed_by=admin, reviewed_at=now)
        await context.bot.send_message(reg["chat_id"], t["approved"])
        verdict = f"✓ Ləğv təsdiqləndi — {admin}. Pulu qaytarandan sonra aşağıdakı düyməni basın."
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("💸 Geri ödənildi", callback_data=f"rf:{reg_id}")]])
        await offer_free_seats(context.bot, reg["training_id"])           # boşalan yer növbəyə
    elif action == "cr":
        db.update_registration(reg_id, status=reg.get("previous_status") or "məlumat göndərildi",
                               reviewed_by=admin, reviewed_at=now)
        await context.bot.send_message(reg["chat_id"], t["rejected"], reply_markup=main_menu(lang))
        verdict = f"✗ Ləğv rədd edildi — {admin}"
    else:
        db.update_registration(reg_id, status="geri ödənildi", refunded_by=admin, refunded_at=now)
        await context.bot.send_message(reg["chat_id"], t["refunded"], reply_markup=main_menu(lang))
        verdict = f"💸 Geri ödənildi — {admin}"
    await query.edit_message_text(f"{query.message.text}\n\n{verdict}"[:4000], reply_markup=markup)
