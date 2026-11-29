"""Planlı işlər: gündəlik xatırlatmalar və aylıq hesabat."""
import asyncio
from datetime import date, datetime, timedelta, timezone

from .. import catalog, config, db
from ..i18n import PAY_TEXTS, REMIND_TEXTS
from ..report import build_report
from .common import ADMIN_CHAT_ID

REMINDER_TODAY_OVERRIDE: date | None = None     # sınaq üçün: məs. date(2027, 1, 11)


async def send_reminders(context) -> tuple[int, int]:
    """Təlimdən 1 gün əvvəl xatırlatma və ödəməyənlərə bir dəfəlik ödəniş xatırlatması."""
    today = REMINDER_TODAY_OVERRIDE or datetime.now(config.BAKU).date()
    tomorrow = today + timedelta(days=1)
    now_utc = datetime.now(timezone.utc)
    payment_after = timedelta(hours=config.PAYMENT_REMINDER_AFTER_HOURS)
    sent_training = sent_payment = 0

    for reg in db.all_registrations():
        training = catalog.TRAININGS_BY_ID.get(reg["training_id"])
        if not training:
            continue
        start = date.fromisoformat(training["baslama"][:10])
        lang = reg.get("language", "az")
        t = REMIND_TEXTS[lang]
        try:
            if reg["status"] in config.PAID_STATUSES and start == tomorrow and not reg.get("reminded_training_at"):
                await context.bot.send_message(reg["chat_id"], t["training"].format(
                    ad=training["ad"], baslama=training["baslama"],
                    saat=training.get("gunluk_saat", "—"), mekan=training.get("mekan", "—")))
                db.update_registration(reg["id"], reminded_training_at=now_utc.isoformat(timespec="seconds"))
                sent_training += 1
            elif (reg["status"] in config.AWAITING_PAYMENT and start > today and not reg.get("reminded_payment_at")
                  and now_utc - datetime.fromisoformat(str(reg["created_at"])) >= payment_after):
                await context.bot.send_message(reg["chat_id"], t["payment"].format(ad=training["ad"]))
                await context.bot.send_message(reg["chat_id"], PAY_TEXTS[lang]["instructions"].format(
                    price=training["qiymet_azn"], ad=training["ad"]))
                db.update_registration(reg["id"], reminded_payment_at=now_utc.isoformat(timespec="seconds"))
                sent_payment += 1
        except Exception as error:          # məsələn, müştəri botu bloklayıb
            print(f"Xatırlatma göndərilmədi ({reg['id']}): {error}")

    if ADMIN_CHAT_ID is not None and (sent_training or sent_payment):
        await context.bot.send_message(
            ADMIN_CHAT_ID, f"Gündəlik xatırlatmalar göndərildi: təlim — {sent_training}, ödəniş — {sent_payment}")
    return sent_training, sent_payment


async def monthly_report_job(context):
    """Hər ayın 1-də keçən ayın hesabatı komanda qrupuna."""
    prev = datetime.now(config.BAKU).replace(day=1) - timedelta(days=1)
    text = await asyncio.to_thread(build_report, catalog.AZ_MONTH_NAMES[prev.month - 1], prev.year)
    if ADMIN_CHAT_ID is not None:
        await context.bot.send_message(ADMIN_CHAT_ID, text[:4000])
