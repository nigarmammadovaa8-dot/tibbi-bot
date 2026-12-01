"""Botun işə salınması.

Terminal / server:   python -m tibbi_bot.main
Colab (notebook):     from tibbi_bot.main import start_in_notebook; app = await start_in_notebook()
"""
import traceback
from datetime import time as dtime

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from . import catalog, config, translation
from .i18n import TECH_ERROR


def bootstrap() -> None:
    """Kataloqu, vektor bazasını və tərcümələri bazadan yükləyir."""
    _, _, _, skipped = catalog.reload_trainings()
    translation.load_translations()
    print(f"Təlimlər: {len(catalog.TRAININGS_BY_ID)} aktiv | tərcümə: {len(translation.TRANSLATIONS)}",
          "| problemli: " + "; ".join(skipped) if skipped else "")


async def on_error(update, context):
    if "Query is too old" in str(context.error):
        return                                       # köhnə düymə: zərərsizdir
    print("XƏTA:", "".join(traceback.format_exception(context.error))[-1500:])
    if config.ADMIN_CHAT_ID is not None:
        try:
            await context.bot.send_message(config.ADMIN_CHAT_ID,
                                           f"⚠️ Bot xətası:\n{type(context.error).__name__}: {context.error}"[:1000])
        except Exception:
            pass
    if isinstance(update, Update) and update.effective_chat and update.effective_chat.id != config.ADMIN_CHAT_ID:
        await context.bot.send_message(update.effective_chat.id, TECH_ERROR)


def build_app() -> Application:
    """Bütün handler-ləri və planlı işləri qoşur."""
    from .bot import admin, jobs, menu, mine, payment, waitlist
    from .bot.registration import build_registration_handler

    if not config.TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN təyin olunmayıb (.env)")
    app = Application.builder().token(config.TELEGRAM_TOKEN).build()

    app.add_handler(build_registration_handler())                       # mütləq birinci
    app.add_handler(CommandHandler("start", menu.start))
    app.add_handler(CommandHandler("chatid", admin.show_chat_id))
    app.add_handler(CommandHandler("test_reminders", admin.on_test_reminders))

    app.add_handler(CallbackQueryHandler(menu.on_lang, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(menu.on_months, pattern=r"^months$"))
    app.add_handler(CallbackQueryHandler(menu.on_month, pattern=r"^month:"))
    app.add_handler(CallbackQueryHandler(menu.on_training_info, pattern=r"^info:"))
    app.add_handler(CallbackQueryHandler(menu.on_rules, pattern=r"^rules:"))

    app.add_handler(CallbackQueryHandler(mine.on_my_list, pattern=r"^mylist$"))
    app.add_handler(CallbackQueryHandler(mine.on_my_reg, pattern=r"^my:"))
    app.add_handler(CallbackQueryHandler(mine.on_edit_start, pattern=r"^ed:"))
    app.add_handler(CallbackQueryHandler(mine.on_cancel_training, pattern=r"^ct:"))
    app.add_handler(CallbackQueryHandler(mine.on_cancel_confirm, pattern=r"^cy:"))
    app.add_handler(CallbackQueryHandler(mine.on_cancel_keep, pattern=r"^cn$"))
    app.add_handler(CallbackQueryHandler(waitlist.on_join_waitlist, pattern=r"^wl:"))

    app.add_handler(MessageHandler((filters.PHOTO | filters.Document.IMAGE) & filters.ChatType.PRIVATE, payment.on_receipt))
    app.add_handler(CallbackQueryHandler(payment.on_receipt_choice, pattern=r"^rcpt:"))
    app.add_handler(CallbackQueryHandler(payment.on_payment_decision, pattern=r"^p[ar]:"))
    app.add_handler(CallbackQueryHandler(payment.on_refund_decision, pattern=r"^(ca|cr|rf):"))

    if config.ADMIN_CHAT_ID is not None:
        admin_only = filters.Chat(chat_id=config.ADMIN_CHAT_ID)
        app.add_handler(CommandHandler("afisa", admin.on_poster_cmd, filters=admin_only))
        app.add_handler(CommandHandler("afisalar", admin.on_posters_month_cmd, filters=admin_only))
        app.add_handler(CommandHandler("yenile", admin.on_reload_cmd, filters=admin_only))
        app.add_handler(CommandHandler("legv_telim", admin.on_cancel_training_cmd, filters=admin_only))
        app.add_handler(CommandHandler("hesabat", admin.on_report_cmd, filters=admin_only))
        app.add_handler(CallbackQueryHandler(admin.on_poster_decision, pattern=r"^(pok|pno):"))
        app.add_handler(CallbackQueryHandler(admin.on_poster_redo, pattern=r"^pre:"))
        app.add_handler(CallbackQueryHandler(admin.on_poster_shared, pattern=r"^psh:"))
        app.add_handler(CallbackQueryHandler(admin.on_cancel_training_decision, pattern=r"^(tcy:|tcn$)"))
        app.add_handler(MessageHandler(admin_only & filters.REPLY & filters.TEXT & ~filters.COMMAND, admin.on_admin_reply))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, menu.on_text))  # sonuncu
    app.add_error_handler(on_error)

    if app.job_queue is None:
        raise RuntimeError("JobQueue yoxdur: pip install 'python-telegram-bot[job-queue]'")
    at_ten = dtime(hour=config.REMINDER_HOUR, minute=0, tzinfo=config.BAKU)
    app.job_queue.run_daily(jobs.send_reminders, time=at_ten, name="daily_reminders")
    app.job_queue.run_monthly(jobs.monthly_report_job, when=at_ten, day=1, name="monthly_report")
    app.job_queue.run_repeating(waitlist.expire_offers_job, interval=3600, first=60, name="waitlist_expiry")
    return app


async def start_in_notebook() -> Application:
    """Colab/Jupyter üçün: işləyən event loop-un içində botu başladır."""
    bootstrap()
    app = build_app()
    await app.initialize()
    await app.start()
    await app.updater.start_polling()
    print("Bot işləyir. Komanda qrupu:", config.ADMIN_CHAT_ID or "qoşulmayıb")
    return app


async def stop_in_notebook(app: Application) -> None:
    await app.updater.stop()
    await app.stop()
    await app.shutdown()


def main() -> None:
    bootstrap()
    build_app().run_polling()


if __name__ == "__main__":
    main()
