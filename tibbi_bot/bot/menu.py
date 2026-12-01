"""Müştəri menyusu: salamlama və dil seçimi, təlimlər (ay → təlim → kart), sərbəst suallar."""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .. import catalog, config, db
from ..agent import safe_ask
from ..i18n import BUTTONS, CARD_BUTTONS, GREETING, MONTH_TR, PICK_TEXT, TEXTS, format_steps, tr
from ..textutil import clean_text
from ..translation import general_rules, name_for
from .common import main_menu, months_keyboard, notify_team, save_lang, small_talk_reply, training_card, user_lang
from .mine import handle_edit_input, show_cancel_list, show_my_regs

LANG_BUTTONS = InlineKeyboardMarkup([[InlineKeyboardButton("🇦🇿 Azərbaycan", callback_data="lang:az"),
                                      InlineKeyboardButton("🇷🇺 Русский", callback_data="lang:ru"),
                                      InlineKeyboardButton("🇬🇧 English", callback_data="lang:en")]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(GREETING, reply_markup=LANG_BUTTONS)


async def on_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    lang = query.data.split(":", 1)[1]
    save_lang(update.effective_user, lang)
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(TEXTS[lang]["welcome"], reply_markup=main_menu(lang))


async def on_months(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    await query.edit_message_text(TEXTS[lang]["choose_month"], reply_markup=months_keyboard(lang=lang))


async def on_month(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    month = query.data.split(":", 1)[1]
    items = catalog.list_trainings(month)
    if not items:
        return await query.edit_message_text(TEXTS[lang]["empty"], reply_markup=months_keyboard(lang=lang))
    buttons = [[InlineKeyboardButton(f"{name_for(str(t['id']), lang)} ({t['baslama']})", callback_data=f"info:{t['id']}")]
               for t in items]
    buttons.append([InlineKeyboardButton(CARD_BUTTONS[lang][2], callback_data="months")])
    await query.edit_message_text(f"{tr(MONTH_TR, month, lang)}: {PICK_TEXT[lang]}", reply_markup=InlineKeyboardMarkup(buttons))


async def on_training_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    training_id = query.data.split(":", 1)[1]
    if training_id not in catalog.TRAININGS_BY_ID:
        return await query.message.reply_text(TEXTS[lang]["empty"])
    db.log_event(update.effective_user.id, "view", training_id)          # aylıq hesabat üçün
    register, rules, _ = CARD_BUTTONS[lang]
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton(register, callback_data=f"regd:{training_id}")],
                                    [InlineKeyboardButton(rules, callback_data=f"rules:{training_id}")]])
    await query.message.reply_text(training_card(training_id, lang), parse_mode="HTML", reply_markup=buttons)


async def on_rules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    training_id = query.data.split(":", 1)[1]
    if training_id not in catalog.md_trainings:
        return
    rules = catalog.parse_fields(catalog.md_trainings[training_id]["body"]).get(config.CONDUCT_LABEL, "—")
    await query.message.reply_text(general_rules(lang, rules))


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Menyu düymələri, redaktə rejimi, qısa söhbət və agentə gedən sərbəst suallar."""
    lang, text = user_lang(update), clean_text(update.message.text)
    t = TEXTS[lang]
    is_button = any(text in labels for labels in BUTTONS.values())
    if context.user_data.get("edit") and not is_button:
        return await handle_edit_input(update, context, text, lang)
    context.user_data.pop("edit", None)

    if text in BUTTONS["trainings"]:
        return await update.message.reply_text(t["choose_month"], reply_markup=months_keyboard(lang=lang))
    if text in BUTTONS["my_regs"]:
        return await show_my_regs(update.message, update.effective_user.id, lang)
    if text in BUTTONS["cancel"]:
        return await show_cancel_list(update.message, update.effective_user.id, lang)
    if text in BUTTONS["language"]:
        return await update.message.reply_text(GREETING, reply_markup=LANG_BUTTONS)
    if text in BUTTONS["operator"]:
        db.log_handoff(f"chat {update.effective_chat.id}: operator istədi", "müştəri operator istədi")
        await notify_team(context, update, "Müştəri operatorla əlaqə istədi", text)
        return await update.message.reply_text(t["operator_done"], reply_markup=main_menu(lang))

    reply = small_talk_reply(text, lang)
    if reply:
        return await update.message.reply_text(reply)

    await update.message.chat.send_action("typing")
    result = await asyncio.to_thread(safe_ask, str(update.effective_chat.id), text, lang)
    steps = format_steps(result["tools_used"], lang) if config.SHOW_STEPS else ""
    await update.message.reply_text((f"{steps}\n\n" if steps else "") + result["answer"][:3800])
    if result["handoff"]:
        await notify_team(context, update, "Bot cavab verə bilmədi", text)
