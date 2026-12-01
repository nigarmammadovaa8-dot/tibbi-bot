"""Gözləmə siyahısı: təlim dolu olanda növbəyə yazılmaq; yer boşalanda növbədəki ilk şəxsə təklif.

Təklif olunan yer WAITLIST_OFFER_HOURS saat həmin şəxs üçün saxlanılır; vaxt bitəndə növbəti şəxsə keçir.
"""
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .. import catalog, config, db
from ..i18n import WAIT_TEXTS
from ..translation import name_for
from .common import ADMIN_CHAT_ID, now_iso, user_lang


def join_button(training_id: str, lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(WAIT_TEXTS[lang]["button"], callback_data=f"wl:{training_id}")]])


def _position(user_id: int, training_id: str) -> int:
    ids = [w["telegram_user_id"] for w in db.waiting_list(training_id)]
    return ids.index(user_id) + 1 if user_id in ids else 0


def mark_registered(user_id: int, training_id: str) -> None:
    """Növbədən gələn şəxs qeydiyyatdan keçəndə onun növbə qeydini bağlayır."""
    (db.sb.table("waitlist").update({"status": "qeydiyyatdan keçdi"}).eq("telegram_user_id", user_id)
     .eq("training_id", training_id).in_("status", list(db.WAIT_ACTIVE)).execute())


async def on_join_waitlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """📋 Gözləmə siyahısına yazıl"""
    query, lang = update.callback_query, user_lang(update)
    await query.answer()
    training_id, uid = query.data.split(":", 1)[1], update.effective_user.id
    if training_id not in catalog.TRAININGS_BY_ID:
        return
    existing = (db.sb.table("waitlist").select("id").eq("telegram_user_id", uid).eq("training_id", training_id)
                .in_("status", list(db.WAIT_ACTIVE)).execute().data)
    if not existing:
        db.sb.table("waitlist").insert({"telegram_user_id": uid, "chat_id": update.effective_chat.id,
                                        "training_id": training_id, "language": lang}).execute()
    key = "already" if existing else "joined"
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(WAIT_TEXTS[lang][key].format(pos=_position(uid, training_id) or 1))
    await offer_free_seats(context.bot, training_id)          # yer artıq boşdursa, dərhal təklif


async def offer_free_seats(bot, training_id: str) -> int:
    """Boş yer varsa, növbədəki ilk şəxslərə təklif göndərir. Qaytarır: göndərilən təklif sayı."""
    training = catalog.TRAININGS_BY_ID.get(training_id)
    if not training:
        return 0
    free = db.free_seats(training)
    sent = 0
    for entry in db.waiting_list(training_id)[:free]:
        lang = entry.get("language") or "az"
        t = WAIT_TEXTS[lang]
        db.sb.table("waitlist").update({"status": "təklif göndərildi", "offered_at": now_iso()}).eq("id", entry["id"]).execute()
        try:
            await bot.send_message(entry["chat_id"], t["offer"].format(ad=name_for(training_id, lang),
                                                                        hours=config.WAITLIST_OFFER_HOURS),
                                   reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(
                                       t["offer_button"], callback_data=f"regd:{training_id}")]]))
            sent += 1
        except Exception as error:
            print(f"Təklif göndərilmədi ({entry['id']}): {error}")
    if sent and ADMIN_CHAT_ID is not None:
        await bot.send_message(ADMIN_CHAT_ID, f"📋 Gözləmə siyahısı: {training['ad']} — {sent} nəfərə yer təklif olundu.")
    return sent


async def expire_offers_job(context) -> None:
    """Hər saat: vaxtı keçmiş təklifləri bağlayır və yeri növbəti şəxsə təklif edir."""
    limit = (datetime.now(timezone.utc) - timedelta(hours=config.WAITLIST_OFFER_HOURS)).isoformat()
    expired = (db.sb.table("waitlist").select("*").eq("status", "təklif göndərildi")
               .lt("offered_at", limit).execute().data)
    for entry in expired:
        db.sb.table("waitlist").update({"status": "vaxtı keçdi"}).eq("id", entry["id"]).execute()
        lang = entry.get("language") or "az"
        if entry["training_id"] in catalog.TRAININGS_BY_ID:
            try:
                await context.bot.send_message(entry["chat_id"], WAIT_TEXTS[lang]["expired"].format(
                    ad=name_for(entry["training_id"], lang)))
            except Exception as error:
                print(f"Bildiriş göndərilmədi ({entry['id']}): {error}")
    for training_id in {e["training_id"] for e in expired}:
        await offer_free_seats(context.bot, training_id)


async def close_for_cancelled_training(bot, training_id: str) -> None:
    """Təlim ləğv olunanda növbədəkilərə bildiriş göndərir və növbəni bağlayır."""
    entries = (db.sb.table("waitlist").select("*").eq("training_id", training_id)
               .in_("status", list(db.WAIT_ACTIVE)).execute().data)
    for entry in entries:
        db.sb.table("waitlist").update({"status": "təlim ləğv edildi"}).eq("id", entry["id"]).execute()
        lang = entry.get("language") or "az"
        try:
            await bot.send_message(entry["chat_id"], WAIT_TEXTS[lang]["cancelled"].format(ad=name_for(training_id, lang)))
        except Exception as error:
            print(f"Bildiriş göndərilmədi ({entry['id']}): {error}")
