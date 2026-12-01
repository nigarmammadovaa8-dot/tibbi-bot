"""Qeydiyyat axını: ay → təlim → ad → telefon → iş yeri → ixtisas → razılıq."""
import re
import uuid

from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup,
                      ReplyKeyboardRemove, Update)
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, ConversationHandler, MessageHandler, filters

from .. import catalog, db
from ..i18n import BUTTONS, MENU_HINT, MONTH_TR, REG_TEXTS, WAIT_TEXTS, tr
from ..textutil import clean_text
from ..translation import name_for
from . import waitlist
from .common import finish, main_menu, now_iso, user_lang
from .payment import send_payment_instructions

PHONE_RE = re.compile(r"^(?:\+?994|0)?(?:10|50|51|55|60|70|77|99)\d{7}$")
REG_MONTH, REG_TRAINING, REG_NAME, REG_PHONE, REG_WORK, REG_SPEC, REG_CONSENT = range(7)


def normalize_phone(raw: str) -> str | None:
    digits = re.sub(r"[^\d+]", "", raw or "")
    return f"+994{digits[-9:]}" if PHONE_RE.match(digits) else None


async def reg_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = user_lang(update)
    context.user_data["reg"] = {"lang": lang}
    buttons = [[InlineKeyboardButton(tr(MONTH_TR, m, lang), callback_data=f"regm:{m}")] for m in catalog.MONTHS]
    await update.message.reply_text(REG_TEXTS[lang]["choose_month"], reply_markup=InlineKeyboardMarkup(buttons))
    return REG_MONTH


async def reg_month(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, reg = update.callback_query, context.user_data["reg"]
    await query.answer()
    items = catalog.list_trainings(query.data.split(":", 1)[1])
    if not items:
        return await finish(query, reg["lang"], REG_TEXTS[reg["lang"]]["empty"])
    buttons = [[InlineKeyboardButton(f"{name_for(t['id'], reg['lang'])} ({t['baslama']})", callback_data=f"regt:{t['id']}")]
               for t in items]
    await query.edit_message_text(REG_TEXTS[reg["lang"]]["choose_training"], reply_markup=InlineKeyboardMarkup(buttons))
    return REG_TRAINING


async def begin_training_registration(update, context, training_id: str, edit: bool):
    """Təlim seçiləndən sonra yoxlamalar (təkrar qeydiyyat, yer limiti) və ad sualı."""
    query, reg = update.callback_query, context.user_data["reg"]
    t, training = REG_TEXTS[reg["lang"]], catalog.TRAININGS_BY_ID[training_id]
    uid = update.effective_user.id
    markup = None
    if any(r["telegram_user_id"] == uid for r in db.active_registrations(training_id)):
        problem = t["duplicate"]
    elif db.free_seats(training, exclude_user=uid) == 0:           # dolu: gözləmə siyahısı təklif olunur
        problem = f"{t['full']}\n{WAIT_TEXTS[reg['lang']]['full_hint']}"
        markup = waitlist.join_button(training_id, reg["lang"])
    else:
        problem = None
    send = query.edit_message_text if edit else query.message.reply_text
    if problem:
        await send(problem, reply_markup=markup)
        await query.message.reply_text(MENU_HINT[reg["lang"]], reply_markup=main_menu(reg["lang"]))
        context.user_data.pop("reg", None)
        return ConversationHandler.END
    reg["training"] = training
    await send(f"{name_for(training_id, reg['lang'])}\n\n{t['ask_name']}")
    return REG_NAME


async def reg_training(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    return await begin_training_registration(update, context, update.callback_query.data.split(":", 1)[1], edit=True)


async def reg_direct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Təlim kartındakı «Qeydiyyatdan keç» düyməsi."""
    await update.callback_query.answer()
    context.user_data["reg"] = {"lang": user_lang(update)}
    return await begin_training_registration(update, context, update.callback_query.data.split(":", 1)[1], edit=False)


async def reg_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reg = context.user_data["reg"]
    name = clean_text(update.message.text)
    if len(name.split()) < 2 or len(name) > 80:
        await update.message.reply_text(REG_TEXTS[reg["lang"]]["bad_name"])
        return REG_NAME
    reg["full_name"] = name
    t = REG_TEXTS[reg["lang"]]
    keyboard = ReplyKeyboardMarkup([[KeyboardButton(t["share_phone"], request_contact=True)]],
                                   resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(t["ask_phone"], reply_markup=keyboard)
    return REG_PHONE


async def reg_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reg = context.user_data["reg"]
    t, contact = REG_TEXTS[reg["lang"]], update.message.contact
    if contact and contact.user_id not in (None, update.effective_user.id):
        phone = None                                   # başqasının kontaktı qəbul olunmur
    else:
        phone = normalize_phone(contact.phone_number if contact else update.message.text)
    if not phone:
        await update.message.reply_text(t["bad_phone"])
        return REG_PHONE
    reg["phone"] = phone
    await update.message.reply_text(t["ask_work"], reply_markup=ReplyKeyboardRemove())
    return REG_WORK


async def reg_work(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reg = context.user_data["reg"]
    reg["workplace"] = clean_text(update.message.text)[:120]
    await update.message.reply_text(REG_TEXTS[reg["lang"]]["ask_spec"])
    return REG_SPEC


async def reg_spec(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reg = context.user_data["reg"]
    reg["specialty"] = clean_text(update.message.text)[:80]
    t = REG_TEXTS[reg["lang"]]
    summary = f"{reg['training']['ad']}\n{reg['full_name']}\n{reg['phone']}\n{reg['workplace']}\n{reg['specialty']}"
    buttons = [[InlineKeyboardButton(t["yes"], callback_data="regc:yes"),
                InlineKeyboardButton(t["no"], callback_data="regc:no")]]
    await update.message.reply_text(t["consent"].format(summary=summary), reply_markup=InlineKeyboardMarkup(buttons))
    return REG_CONSENT


async def reg_consent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, reg = update.callback_query, context.user_data.get("reg")
    await query.answer()
    if not reg:
        lang = user_lang(update)
        return await finish(query, lang, REG_TEXTS[lang]["restart"])
    t, training = REG_TEXTS[reg["lang"]], reg["training"]
    if query.data != "regc:yes":
        context.user_data.pop("reg", None)
        return await finish(query, reg["lang"], t["cancelled"])
    now = now_iso()
    db.insert_registration({
        "id": str(uuid.uuid4()), "created_at": now, "consent_at": now,
        "telegram_user_id": update.effective_user.id, "chat_id": update.effective_chat.id,
        "training_id": str(training["id"]), "training_name": training["ad"],
        "full_name": reg["full_name"], "phone": reg["phone"], "workplace": reg["workplace"],
        "specialty": reg["specialty"], "language": reg["lang"], "status": "qeydiyyatdan keçdi",
    })
    db.log_event(update.effective_user.id, "register", str(training["id"]))
    waitlist.mark_registered(update.effective_user.id, str(training["id"]))
    context.user_data.pop("reg", None)
    await send_payment_instructions(query.message, training, reg["lang"])
    return await finish(query, reg["lang"], t["done"].format(
        ad=training["ad"], baslama=training["baslama"], qiymet=training["qiymet_azn"]))


async def reg_consent_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Razılıq addımında müştəri yazı yazarsa, düyməni basmağı xatırladır."""
    lang = context.user_data.get("reg", {}).get("lang", user_lang(update))
    await update.message.reply_text(REG_TEXTS[lang]["press_button"])
    return REG_CONSENT


async def reg_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = context.user_data.pop("reg", {}).get("lang", user_lang(update))
    await update.message.reply_text(REG_TEXTS[lang]["cancelled"], reply_markup=main_menu(lang))
    return ConversationHandler.END


def build_registration_handler() -> ConversationHandler:
    text_only = filters.TEXT & ~filters.COMMAND
    return ConversationHandler(
        entry_points=[MessageHandler(filters.Text(list(BUTTONS["register"])) & filters.ChatType.PRIVATE, reg_start),
                      CallbackQueryHandler(reg_direct, pattern=r"^regd:")],
        states={
            REG_MONTH: [CallbackQueryHandler(reg_month, pattern=r"^regm:")],
            REG_TRAINING: [CallbackQueryHandler(reg_training, pattern=r"^regt:")],
            REG_NAME: [MessageHandler(text_only, reg_name)],
            REG_PHONE: [MessageHandler(filters.CONTACT | text_only, reg_phone)],
            REG_WORK: [MessageHandler(text_only, reg_work)],
            REG_SPEC: [MessageHandler(text_only, reg_spec)],
            REG_CONSENT: [CallbackQueryHandler(reg_consent, pattern=r"^regc:"),
                          MessageHandler(text_only, reg_consent_text)],
        },
        fallbacks=[CommandHandler("cancel", reg_cancel)],
    )
