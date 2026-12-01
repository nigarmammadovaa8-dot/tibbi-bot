"""Komanda qrupu: müştəriyə cavab, afişalar, təlimlərin idarəsi, hesabat. Kritik hərəkətlər insan təsdiqi ilə."""
import asyncio
import html
import io
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from .. import catalog, config, db, translation
from ..i18n import CHANGE_TEXTS, FIELD_NAMES, LANGS, TCANCEL_TEXTS
from ..poster import make_caption, poster_bytes
from ..report import build_report
from . import waitlist
from .common import ADMIN_CHAT_ID, answer_quietly, main_menu, now_iso
from .jobs import send_reminders

CHAT_TAG_RE = re.compile(r"#chat(\d+)")


# ---------- Müştəriyə cavab ----------
async def on_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin botun mesajına reply edəndə cavab müştəriyə göndərilir."""
    replied = update.message.reply_to_message
    if not replied or replied.from_user.id != context.bot.id:
        return                                    # adi qrup söhbətinə qarışmırıq
    match = CHAT_TAG_RE.search(replied.text or replied.caption or "")
    if not match:
        return await update.message.reply_text("Bu mesajda müştəri yoxdur. Müştəri sorğusuna reply edin.")
    await context.bot.send_message(int(match.group(1)), f"Əməkdaşımızın cavabı:\n{update.message.text}")
    await update.message.reply_text("Müştəriyə göndərildi ✓")


async def show_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Bu söhbətin ID-si: {update.effective_chat.id}")


async def on_test_reminders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xatırlatmaları dərhal işə salır (sınaq üçün)."""
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return
    sent_training, sent_payment = await send_reminders(context)
    await update.message.reply_text(f"Göndərildi: təlim — {sent_training}, ödəniş — {sent_payment}")


async def on_report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/hesabat [Ay] [il]"""
    args = context.args
    try:
        text = await asyncio.to_thread(build_report, args[0] if args else None, args[1] if len(args) > 1 else None)
    except ValueError as error:
        return await update.message.reply_text(str(error))
    await update.message.reply_text(text[:4000])


# ---------- Afişalar: /afisa → Təsdiq/Rədd → Instagram paketi ----------
def poster_buttons(poster_id: int, training_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✓ Təsdiq", callback_data=f"pok:{poster_id}"),
         InlineKeyboardButton("✗ Rədd", callback_data=f"pno:{poster_id}")],
        [InlineKeyboardButton("🔄 Yenidən", callback_data=f"pre:{training_id}")]])


async def send_poster_for_review(bot, training_id: str):
    """Afişanı hazırlayır, bazada 'gözləyir' kimi qeyd edir və qrupa düymələrlə göndərir."""
    data = await asyncio.to_thread(poster_bytes, training_id)
    caption = make_caption(training_id)
    poster_id = db.sb.table("posters").insert({"training_id": training_id, "caption": caption}).execute().data[0]["id"]
    await bot.send_document(ADMIN_CHAT_ID, document=io.BytesIO(data), filename=f"afisa_{training_id}.png",
                            caption=f"AFİŞA #{poster_id}\n{catalog.TRAININGS_BY_ID[training_id]['ad']}\nStatus: gözləyir",
                            reply_markup=poster_buttons(poster_id, training_id))
    await bot.send_message(ADMIN_CHAT_ID, f"Instagram mətni (afişa #{poster_id}):\n\n{caption}")


async def on_poster_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/afisa TLM-2027-01-1"""
    if not context.args:
        return await update.message.reply_text("İstifadə: /afisa TLM-2027-01-1\nBütün ay üçün: /afisalar Yanvar")
    training_id = context.args[0].strip().upper()
    if training_id not in catalog.TRAININGS_BY_ID:
        return await update.message.reply_text(f"«{training_id}» ID-li təlim tapılmadı.")
    await update.message.reply_text("Afişa hazırlanır...")
    await send_poster_for_review(context.bot, training_id)


async def on_posters_month_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/afisalar Yanvar — ayın bütün təlimləri üçün afişa."""
    if not context.args:
        return await update.message.reply_text("İstifadə: /afisalar Yanvar")
    month = " ".join(context.args)
    items = catalog.list_trainings(month)
    if not items:
        return await update.message.reply_text(f"«{month}» ayında təlim tapılmadı.")
    await update.message.reply_text(f"{len(items)} afişa hazırlanır...")
    for t in items:
        await send_poster_for_review(context.bot, str(t["id"]))


async def send_instagram_package(bot, poster_id, training_id: str, data: bytes):
    """Təsdiqdən sonra: Instagram üçün hazır fayl və kopyalanan mətn (qaralama rejimi)."""
    await bot.send_document(
        ADMIN_CHAT_ID, document=io.BytesIO(data), filename=f"instagram_{training_id}.png",
        caption=(f"📤 INSTAGRAM ÜÇÜN HAZIR — afişa #{poster_id}\n1) Faylı aç və qalereyada saxla\n"
                 "2) Instagram → + → Post → şəkli seç\n3) Aşağıdakı mətnə toxun (kopyalanır) və yapışdır"))
    await bot.send_message(
        ADMIN_CHAT_ID, f"<pre>{html.escape(make_caption(training_id))}</pre>", parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Instagram-da paylaşdım", callback_data=f"psh:{poster_id}")]]))


async def on_poster_decision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """✓ Təsdiq / ✗ Rədd"""
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    action, poster_id = query.data.split(":", 1)
    rows = db.sb.table("posters").select("*").eq("id", int(poster_id)).execute().data
    if not rows or rows[0]["status"] != "gözləyir":
        return await query.answer("Bu afişa artıq işlənib.", show_alert=True)
    await query.answer()
    poster, admin, now = rows[0], update.effective_user.full_name, now_iso()
    if action == "pok":
        path = f"{poster['training_id']}/{poster_id}.png"
        data = await asyncio.to_thread(poster_bytes, poster["training_id"])
        db.sb.storage.from_("posters").upload(path, data, {"content-type": "image/png", "upsert": "true"})
        db.sb.table("posters").update({"status": "təsdiqləndi", "storage_path": path,
                                       "reviewed_by": admin, "reviewed_at": now}).eq("id", int(poster_id)).execute()
        verdict = f"✓ Təsdiqləndi — {admin}"
        await send_instagram_package(context.bot, poster_id, poster["training_id"], data)
    else:
        db.sb.table("posters").update({"status": "rədd edildi", "reviewed_by": admin,
                                       "reviewed_at": now}).eq("id", int(poster_id)).execute()
        verdict = f"✗ Rədd edildi — {admin}"
    caption = (query.message.caption or "").replace("Status: gözləyir", f"Status: {verdict}")
    await query.edit_message_caption(caption=caption[:1024], reply_markup=None)


async def on_poster_redo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """🔄 Yenidən — afişanı yenidən hazırlayır."""
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    await query.answer("Yenidən hazırlanır...")
    await send_poster_for_review(context.bot, query.data.split(":", 1)[1])


async def on_poster_shared(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """✅ Instagram-da paylaşdım"""
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    poster_id = int(query.data.split(":", 1)[1])
    rows = db.sb.table("posters").select("status").eq("id", poster_id).execute().data
    if not rows or rows[0]["status"] != "təsdiqləndi":
        return await query.answer("Bu afişa artıq qeyd olunub.", show_alert=True)
    await query.answer()
    admin = update.effective_user.full_name
    db.sb.table("posters").update({"status": "paylaşıldı", "posted_by": admin, "posted_at": now_iso()}).eq("id", poster_id).execute()
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(f"✅ Afişa #{poster_id} Instagram-da paylaşıldı — {admin}")


# ---------- Təlimlərin idarəsi: /yenile, /legv_telim ----------
async def notify_changes(bot, changes: dict) -> int:
    """Dəyişən təlimlərə qeydiyyatdan keçənlərə öz dillərində bildiriş göndərir."""
    sent = 0
    for r in db.all_registrations():
        if r["training_id"] not in changes or r["status"] not in config.ACTIVE_STATUSES:
            continue
        lang = r.get("language", "az")
        lines = [f"{FIELD_NAMES[k][LANGS.index(lang)]}: {old} → {new}"
                 for k, (old, new) in changes[r["training_id"]].items()]
        try:
            await bot.send_message(r["chat_id"], CHANGE_TEXTS[lang].format(
                ad=translation.name_for(r["training_id"], lang), changes="\n".join(lines)))
            sent += 1
        except Exception as error:
            print(f"Bildiriş göndərilmədi ({r['id']}): {error}")
    return sent


def stale_posters(training_ids) -> list[dict]:
    """Məlumatı dəyişən və ya ləğv olunan təlimlərin artıq hazırlanmış afişaları (köhnəlib)."""
    if not training_ids:
        return []
    return (db.sb.table("posters").select("id, training_id, status").in_("training_id", list(training_ids))
            .in_("status", ["gözləyir", "təsdiqləndi", "paylaşıldı"]).order("id").execute().data)


async def on_reload_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/yenile — təlimləri bazadan yeniləyir, müştərilərə bildiriş göndərir, köhnəlmiş afişaları göstərir."""
    await update.message.reply_text("Təlimlər bazadan yenilənir (1-2 dəqiqə)...")
    new_ids, removed, changes, skipped = await asyncio.to_thread(catalog.reload_trainings)
    sent = await notify_changes(context.bot, changes)
    stale = stale_posters(set(changes) | set(removed))
    offered = 0
    for tid in list(catalog.TRAININGS_BY_ID):                  # yer sayı artıbsa, növbəyə təklif
        offered += await waitlist.offer_free_seats(context.bot, tid)
    translation.load_translations()
    untranslated = [t for t in catalog.TRAININGS_BY_ID if t not in translation.TRANSLATIONS]
    lines = [f"✓ Yeniləndi: {len(catalog.TRAININGS_BY_ID)} aktiv təlim",
             f"Yeni: {', '.join(new_ids) or '—'}", f"Siyahıdan çıxan: {', '.join(removed) or '—'}",
             f"Dəyişən: {', '.join(changes) or '—'} (müştərilərə bildiriş: {sent})"]
    if skipped:
        lines.append("⚠️ Problemli: " + "; ".join(skipped))
    if untranslated:
        lines.append(f"Tərcümə olunmayıb: {len(untranslated)} təlim")
    if offered:
        lines.append(f"📋 Gözləmə siyahısından yer təklif olundu: {offered} nəfər")
    if stale:
        lines.append("🖼 Köhnəlmiş afişa və postlar (yenidən hazırlayın: /afisa ID):")
        lines += [f"- afişa #{p['id']} — {p['training_id']} ({p['status']})" for p in stale]
    await update.message.reply_text("\n".join(lines))


async def on_cancel_training_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/legv_telim TLM-... — əvvəlcə təsdiq soruşur."""
    if not context.args:
        return await update.message.reply_text("İstifadə: /legv_telim TLM-2027-01-1")
    tid = context.args[0].strip().upper()
    if tid not in catalog.TRAININGS_BY_ID:
        return await update.message.reply_text(f"«{tid}» ID-li aktiv təlim tapılmadı.")
    regs = db.active_registrations(tid)
    paid = sum(r["status"] in config.PAID_LIKE for r in regs)
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton("✓ Bəli, ləğv et", callback_data=f"tcy:{tid}"),
                                     InlineKeyboardButton("✗ Xeyr", callback_data="tcn")]])
    await update.message.reply_text(
        f"«{catalog.TRAININGS_BY_ID[tid]['ad']}» ({tid}) təlimi ləğv olunsun?\n"
        f"Aktiv qeydiyyat: {len(regs)} (ödəniş edən: {paid})\n"
        "Hamıya bildiriş gedəcək, ödəniş edənlər üçün geri ödəniş prosesi başlayacaq.", reply_markup=buttons)


async def on_cancel_training_decision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return await query.answer("İcazə yoxdur", show_alert=True)
    await answer_quietly(query)
    if query.data == "tcn":
        return await query.edit_message_text(f"{query.message.text}\n\n✗ Ləğv edilmədi")
    tid = query.data.split(":", 1)[1]
    if tid not in catalog.TRAININGS_BY_ID:
        return await query.edit_message_text(f"{query.message.text}\n\nBu təlim artıq ləğv olunub.")

    admin, now = update.effective_user.full_name, now_iso()
    price = catalog.TRAININGS_BY_ID[tid]["qiymet_azn"]
    db.sb.table("trainings").update({"is_active": False}).eq("id", tid).execute()
    unpaid = paid = 0
    for r in db.active_registrations(tid):
        lang = r.get("language", "az")
        if r["status"] in config.PAID_LIKE:
            db.update_registration(r["id"], status="ləğv təsdiqləndi", previous_status=r["status"],
                                   cancelled_at=now, reviewed_by=admin, reviewed_at=now)
            text, paid = TCANCEL_TEXTS[lang]["paid"], paid + 1
            await context.bot.send_message(
                ADMIN_CHAT_ID,
                f"GERİ ÖDƏNİŞ (təlim ləğv olundu)\nMüştəri: {r['full_name']}\nTelefon: {r['phone']}\n"
                f"Təlim: {r['training_name']}\nMəbləğ: {price} AZN\n\n#chat{r['chat_id']}",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💸 Geri ödənildi", callback_data=f"rf:{r['id']}")]]))
        else:
            db.update_registration(r["id"], status="təlim ləğv edildi", cancelled_at=now)
            text, unpaid = TCANCEL_TEXTS[lang]["unpaid"], unpaid + 1
        try:
            await context.bot.send_message(r["chat_id"], text.format(ad=translation.name_for(tid, lang)),
                                           reply_markup=main_menu(lang))
        except Exception as error:
            print(f"Bildiriş göndərilmədi ({r['id']}): {error}")
    await waitlist.close_for_cancelled_training(context.bot, tid)
    await asyncio.to_thread(catalog.reload_trainings)
    await query.edit_message_text(f"{query.message.text}\n\n✓ Ləğv olundu — {admin}\n"
                                  f"Bildiriş: {unpaid + paid} (geri ödəniş: {paid})")
