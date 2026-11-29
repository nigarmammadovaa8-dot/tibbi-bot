"""Botun ortaq köməkçiləri: dil, menyu, klaviaturalar, təlim kartı, komandaya bildiriş."""
import html
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.ext import ConversationHandler

from .. import catalog, config, db
from ..i18n import CONTENT_NOTE, LABEL_TR, MENU_HINT, MONTH_TR, SMALL_TALK, TEXTS, tr
from ..textutil import clean_text, normalize
from ..translation import TRANSLATIONS, name_for, tr_field

ADMIN_CHAT_ID = config.ADMIN_CHAT_ID
LANG_CACHE: dict[int, str] = {}


def now_iso() -> str:
    return db.now_iso()


def user_lang(update: Update) -> str:
    """Müştərinin seçdiyi dil (bot_users cədvəlində saxlanılır)."""
    uid = update.effective_user.id
    if uid not in LANG_CACHE:
        rows = db.sb.table("bot_users").select("language").eq("telegram_user_id", uid).execute().data
        code = (update.effective_user.language_code or "")[:2]
        LANG_CACHE[uid] = rows[0]["language"] if rows else (code if code in ("ru", "en") else "az")
    return LANG_CACHE[uid]


def save_lang(user, lang: str) -> None:
    db.sb.table("bot_users").upsert({"telegram_user_id": user.id, "language": lang,
                                     "first_name": user.first_name, "updated_at": now_iso()}).execute()
    LANG_CACHE[user.id] = lang


def main_menu(lang: str) -> ReplyKeyboardMarkup:
    t = TEXTS[lang]
    return ReplyKeyboardMarkup([[t["trainings"], t["register"]], [t["my_regs"], t["cancel"]],
                                [t["operator"], t["language"]]], resize_keyboard=True)


def months_keyboard(prefix: str = "month", lang: str = "az") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(MONTH_TR, m, lang), callback_data=f"{prefix}:{m}")]
                                 for m in catalog.MONTHS])


# Kartda əsas rəqəmlər həmişə bazadan (mətn köhnəlsə belə səhv qiymət göstərilmir)
FACT_LABELS = {"Tarix": lambda r: catalog.format_dates(r["baslama"], r.get("bitme")),
               "DDT balı": lambda r: str(r.get("ddt_bali") or "—"),
               "Qiymət": lambda r: f"{r['qiymet_azn']} AZN",
               "İştirakçıların maksimum sayı": lambda r: str(r.get("max_istirakci") or "—")}


def training_card(training_id: str, lang: str = "az") -> str:
    """Təlimin bütün sahələri Telegram üçün (HTML), seçilmiş dildə."""
    training, rec = catalog.md_trainings[training_id], catalog.TRAININGS_BY_ID[training_id]
    translated = lang != "az" and training_id in TRANSLATIONS
    lines = [f"<b>{html.escape(name_for(training_id, lang))}</b>", f"ID: {training_id}"]
    if lang in CONTENT_NOTE and not translated:
        lines.append(f"<i>{CONTENT_NOTE[lang]}</i>")
    lines.append("")
    for label, value in catalog.parse_fields(training["body"]).items():
        if label == config.CONDUCT_LABEL:
            continue
        value = FACT_LABELS[label](rec) if label in FACT_LABELS else tr_field(training_id, lang, label, value)
        value = "\n".join(line.strip() for line in str(value).splitlines())
        lines.append(f"<b>{html.escape(tr(LABEL_TR, label, lang))}:</b> {html.escape(value)}")
    return "\n".join(lines)[:4000]


def small_talk_reply(text: str, lang: str) -> str | None:
    """Qısa nəzakət mesajlarına modelsiz cavab. Sual varsa (?), None qaytarır və mesaj agentə gedir."""
    clean = normalize(re.sub(r"[!.,)(👍🙏😊]+", " ", clean_text(text))).strip()
    if "?" in text or not clean or len(clean.split()) > 5:
        return None
    for pattern, replies in SMALL_TALK:
        if pattern.search(clean):
            return replies[lang]
    return None


async def finish(query, lang: str, text: str):
    """Söhbət addımını bitirir və əsas menyunu geri qaytarır."""
    await query.edit_message_text(text)
    await query.message.reply_text(MENU_HINT[lang], reply_markup=main_menu(lang))
    return ConversationHandler.END


async def back_to_menu(query, lang: str, text: str):
    await query.edit_message_text(text)
    await query.message.reply_text(MENU_HINT[lang], reply_markup=main_menu(lang))


async def notify_team(context, update: Update, reason: str, text: str) -> None:
    """Müştəri sorğusunu komanda qrupuna göndərir. #chat etiketi cavabın kimə gedəcəyini bildirir."""
    if ADMIN_CHAT_ID is None:
        print("XƏBƏRDARLIQ: komanda qrupu qoşulmayıb (ADMIN_CHAT_ID yoxdur)")
        return
    user = update.effective_user
    who = user.full_name + (f" (@{user.username})" if user.username else "")
    message = (f"Səbəb: {reason}\nMüştəri: {who}\nMesaj: {text}\n\n"
               f"#chat{update.effective_chat.id}\nCavab vermək üçün bu mesaja reply edin.")
    await context.bot.send_message(ADMIN_CHAT_ID, message[:4000])


async def answer_quietly(query, *args, **kwargs) -> None:
    """Düymə cavabı; cavab vaxtı keçibsə (köhnə düymə), əməliyyat yenə davam edir."""
    try:
        await query.answer(*args, **kwargs)
    except Exception:
        pass
