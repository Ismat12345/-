"""Solo Leveling uslubidagi Telegram bot — "Tizim"."""
import html
import logging
import os
from datetime import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from ai import SystemAI
from db import STAT_NAMES, STATS, Store

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # so'rov URL'larida bot tokeni bor, logga yozilmasin

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
OWNER_ID = int(os.environ["OWNER_TELEGRAM_ID"])  # bot faqat egasiga javob beradi
TZ = ZoneInfo(os.getenv("TZ_NAME", "Asia/Tashkent"))

store = Store(os.getenv("DB_PATH", "solo.db"))
ai = SystemAI(store)

e = html.escape


def bar(cur: int, total: int, width: int = 12) -> str:
    filled = round(width * cur / total) if total else 0
    return "▰" * filled + "▱" * (width - filled)


def render_status(uid: int) -> str:
    s = store.status(uid)
    lines = [
        "<b>━━━━━━ [ STATUS ] ━━━━━━</b>",
        f"<b>Ism:</b> {e(s['name'])}",
        f"<b>Rank:</b> {s['rank']}    <b>Level:</b> {s['level']}",
        f"<b>XP:</b> {bar(s['cur'], s['need'])} {s['cur']}/{s['need']}",
        f"<b>Ketma-ket:</b> {s['streak']} kun",
        "",
        "<b>[ STATLAR ]</b>",
    ]
    for st in STATS:
        v = s["stats"].get(st, 0)
        lines.append(f"<code>{st:<5}</code> {bar(v, 100, 10)} {v:>3}  <i>{e(STAT_NAMES[st])}</i>")
    return "\n".join(lines)


def render_quests(uid: int) -> str:
    qs = store.quests(uid)
    lines = ["<b>━━━━ [ KUNDALIK VAZIFA ] ━━━━</b>"]
    for q in [x for x in qs if x["daily"]]:
        mark = "✅" if q["done"] else "⬜"
        lines.append(f"{mark} <code>#{q['id']}</code> [{q['stat']}] {e(q['title'])}  <i>+{q['xp']} XP</i>")
    other = [x for x in qs if not x["daily"]]
    if other:
        lines += ["", "<b>[ MAXSUS QUESTLAR ]</b>"]
        lines += [f"⬜ <code>#{q['id']}</code> [{q['stat']}] {e(q['title'])}  <i>+{q['xp']} XP</i>" for q in other]
    if store.missed_yesterday(uid):
        lines += ["", "⚠️ <b>JAZO ZONASI:</b> kecha kundalik vazifa tugallanmadi. Bugun STR ikki baravar."]
    lines += ["", "Bajarish: <code>/done 3</code>"]
    return "\n".join(lines)


def render_traits(uid: int, kind: str) -> str:
    title = "KUCHLI TOMONLAR" if kind == "strength" else "ZAIF TOMONLAR"
    items = store.traits(uid, kind)
    if not items:
        return f"<b>[ {title} ]</b>\nHali yo'q. Kuningiz haqida yozing yoki /analyze bosing."
    lines = [f"<b>━━━━ [ {title} ] ━━━━</b>"]
    for t in items:
        lines.append(f"• <code>#{t['id']}</code> <b>{e(t['text'])}</b>\n  <i>Dalil: {e(t['evidence'])}</i>")
    return "\n".join(lines)


def render_panel(name: str, spec: dict) -> str:
    lines = [f"<b>━━━━ [ {e(spec.get('title', name).upper())} ] ━━━━</b>"]
    for f in spec.get("fields", []):
        lines.append(f"<b>{e(f['label'])}:</b> {e(f['value'])}")
    return "\n".join(lines)


async def send(update: Update, text: str, parse_html: bool = True) -> None:
    for i in range(0, len(text), 4000):  # Telegram limiti 4096
        await update.effective_message.reply_text(
            text[i:i + 4000], parse_mode=ParseMode.HTML if parse_html else None)


def owner_only(fn):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or update.effective_user.id != OWNER_ID:
            return
        store.ensure_player(OWNER_ID, update.effective_user.first_name or "Player")
        return await fn(update, context)
    return wrapper


@owner_only
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send(update, "<b>[ TIZIM ]</b>\nSiz o'yinchi sifatida ro'yxatga olindingiz.\n"
                       "Kundalik vazifalar har kuni 07:00 da beriladi.\n\n" + HELP)


HELP = """<b>Buyruqlar</b>
/status — Status oynasi
/quests — Kundalik vazifa va questlar
/done 3 — #3 questni bajarildi deb belgilash
/addquest INT 50 MTCNA darsini tugatish — yangi quest
/log Bugun 1 soat Linux o'qidim — kundalik yozuv
/strong — kuchli tomonlar
/weak — zaif tomonlar
/analyze — Claude chuqur tahlil qiladi
/newpanel Moliya: kredit qoldig'i, oylik, xarajat limiti — bitta buyruq bilan yangi panel
/panels — panellar ro'yxati
/panel moliya — panelni ko'rish
/delpanel moliya — panelni o'chirish
/forget 5 — #5 xususiyatni o'chirish

Oddiy xabar yozsangiz — Tizim (Claude) javob beradi, yozuvlaringizni o'zi saqlaydi."""


@owner_only
async def cmd_help(update, context):
    await send(update, HELP)


@owner_only
async def cmd_status(update, context):
    await send(update, render_status(update.effective_user.id))


@owner_only
async def cmd_quests(update, context):
    await send(update, render_quests(update.effective_user.id))


@owner_only
async def cmd_done(update, context):
    uid = update.effective_user.id
    if not context.args or not context.args[0].lstrip("#").isdigit():
        await send(update, "Misol: <code>/done 3</code>")
        return
    try:
        r = store.complete_quest(uid, int(context.args[0].lstrip("#")))
    except ValueError as err:
        await send(update, f"⚠️ {e(str(err))}")
        return
    msg = f"<b>[ QUEST BAJARILDI ]</b>\n{e(r['title'])}\n+{r['xp']} XP"
    if r["bonus"]:
        msg += f"\n\n<b>[ KUNDALIK VAZIFA TO'LIQ BAJARILDI ]</b> +{r['bonus']} XP bonus"
    if r["level_after"] > r["level_before"]:
        msg += f"\n\n⚡ <b>LEVEL UP!</b> {r['level_before']} → {r['level_after']}"
    await send(update, msg)


@owner_only
async def cmd_addquest(update, context):
    args = context.args
    if len(args) < 3 or args[0].upper() not in STATS or not args[1].isdigit():
        await send(update, "Misol: <code>/addquest INT 50 MTCNA 1-modulini tugatish</code>")
        return
    qid = store.add_quest(update.effective_user.id, " ".join(args[2:]), args[0], int(args[1]), daily=False)
    await send(update, f"<b>[ YANGI QUEST ]</b> #{qid} qo'shildi.")


@owner_only
async def cmd_log(update, context):
    text = " ".join(context.args)
    if not text:
        await send(update, "Misol: <code>/log Bugun 1 soat Linux o'qidim</code>")
        return
    lid = store.add_log(update.effective_user.id, text)
    await send(update, f"<b>[ DAILY LOG ]</b> #{lid} saqlandi.")


@owner_only
async def cmd_strong(update, context):
    await send(update, render_traits(update.effective_user.id, "strength"))


@owner_only
async def cmd_weak(update, context):
    await send(update, render_traits(update.effective_user.id, "weakness"))


@owner_only
async def cmd_forget(update, context):
    ok = context.args and context.args[0].isdigit() and store.delete_trait(update.effective_user.id, int(context.args[0]))
    await send(update, "O'chirildi." if ok else "Misol: <code>/forget 5</code>")


@owner_only
async def cmd_panels(update, context):
    names = store.panels(update.effective_user.id)
    await send(update, "<b>[ PANELLAR ]</b>\n" + ("\n".join(f"• /panel {e(n)}" for n in names) or "Hali yo'q. /newpanel"))


@owner_only
async def cmd_panel(update, context):
    name = " ".join(context.args)
    spec = store.panel(update.effective_user.id, name) if name else None
    await send(update, render_panel(name, spec) if spec else "Panel topilmadi. Ro'yxat: /panels")


@owner_only
async def cmd_delpanel(update, context):
    ok = context.args and store.delete_panel(update.effective_user.id, " ".join(context.args))
    await send(update, "Panel o'chirildi." if ok else "Panel topilmadi.")


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE, prompt: str, remember: bool = True):
    await update.effective_chat.send_action(ChatAction.TYPING)
    reply = await ai.ask(update.effective_user.id, prompt, remember=remember)
    await send(update, reply, parse_html=False)


@owner_only
async def cmd_newpanel(update, context):
    desc = " ".join(context.args)
    if not desc:
        await send(update, "Misol: <code>/newpanel Moliya: kredit qoldig'i, oylik, xarajat limiti</code>")
        return
    await ask_ai(update, context,
                 f"[BUYRUQ /newpanel] create_panel vositasi bilan shu panelni yarat: {desc}. "
                 "Ma'lum qiymatlarni yozuvlarimdan to'ldir, noma'lumlariga '?' qo'y. Javobda panelni qisqa ko'rsat.",
                 remember=False)


@owner_only
async def cmd_analyze(update, context):
    await ask_ai(update, context,
                 "[BUYRUQ /analyze] get_overview bilan barcha yozuvlarimni ko'rib chiq. Chuqur tahlil qil: "
                 "1) kuchli tomonlar, 2) zaif tomonlar va ularning qaytariladigan naqshlari, 3) oxirgi kunlardagi o'sish, "
                 "4) keyingi 7 kun uchun 3 ta aniq quest. Yangi kuchli/zaif tomonlarni dalil bilan add_trait qil, "
                 "questlarni add_quest qil. Takrorlama.",
                 remember=False)


@owner_only
async def on_text(update, context):
    await ask_ai(update, context, update.effective_message.text)


async def morning(context: ContextTypes.DEFAULT_TYPE):
    for uid in store.player_ids():
        await context.bot.send_message(uid, "<b>[ TIZIM ]</b> Yangi kun. Kundalik vazifa berildi.\n\n" + render_quests(uid),
                                       parse_mode=ParseMode.HTML)


async def evening(context: ContextTypes.DEFAULT_TYPE):
    for uid in store.player_ids():
        left = [q for q in store.quests(uid) if q["daily"] and not q["done"]]
        if left:
            await context.bot.send_message(
                uid, f"⚠️ <b>[ OGOHLANTIRISH ]</b> Kun tugashiga oz qoldi. Bajarilmagan: {len(left)} ta.\n\n" + render_quests(uid),
                parse_mode=ParseMode.HTML)


def main():
    app = Application.builder().token(TOKEN).concurrent_updates(True).build()  # Claude javobi kutilayotganda buyruqlar bloklanmasin
    for name, fn in [("start", cmd_start), ("help", cmd_help), ("status", cmd_status), ("quests", cmd_quests),
                     ("done", cmd_done), ("addquest", cmd_addquest), ("log", cmd_log), ("strong", cmd_strong),
                     ("weak", cmd_weak), ("forget", cmd_forget), ("panels", cmd_panels), ("panel", cmd_panel),
                     ("delpanel", cmd_delpanel), ("newpanel", cmd_newpanel), ("analyze", cmd_analyze)]:
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.job_queue.run_daily(morning, time(7, 0, tzinfo=TZ))
    app.job_queue.run_daily(evening, time(21, 0, tzinfo=TZ))
    app.run_polling()


if __name__ == "__main__":
    main()
