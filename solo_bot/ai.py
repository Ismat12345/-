"""Claude bilan suhbat: "Tizim" o'yinchining ma'lumotlarini vositalar (tools) orqali o'qiydi va yangilaydi."""
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import anthropic
from anthropic import beta_async_tool

from db import STATS, Store

log = logging.getLogger(__name__)
MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
PROFILE_PATH = Path(__file__).with_name("profile.md")

SYSTEM_TEMPLATE = """Sen "Tizim"san — Solo Leveling animesidagi tizim uslubida ishlaydigan shaxsiy o'sish yordamchisi.
O'yinchi bilan o'zbek tilida (lotin), qisqa, aniq va hurmat bilan gaplashasan.

Asosiy qoidalar:
- Fantastika emas, real hayot: kuch = sog'liq, bilim, intizom, moliya, o'zini boshqarish.
- Motivatsiya beradi, lekin yolg'on maqtamaydi. Xato bo'lsa — ochiq aytadi, yechimi bilan.
- Har bir xulosa o'yinchining yozuvlaridagi faktga tayansin. Taxmin bo'lsa — "taxmin" deb belgila.
- Kuchli yoki zaif tomonni faqat kamida bitta aniq fakt (dalil) bilan add_trait orqali saqla. Takrorlama: avval get_overview'dagi ro'yxatni ko'r.
- O'yinchi kunida nima qilganini aytsa — add_log bilan yoz; mos kunlik quest bajarilgan bo'lsa — complete_quest.
- Statni faqat haqiqiy o'zgarishda, kichik qadam bilan o'zgartir (adjust_stat, -3..+3) va sababini ayt.
- Yangi maqsad yoki vazifa chiqsa — add_quest. Yangi kuzatuv oynasi kerak bo'lsa — create_panel.
- Pul, treyding, qarz kabi xavfli qarorlarda shoshilinchlikni to'xtat: 24 soat qoidasi, raqamlar bilan hisob.
- Ruhiy holat og'ir bo'lsa (umidsizlik, o'ziga zarar fikrlari) — o'yin uslubini to'xtat, insondek gaplash,
  yaqinlari yoki mutaxassis bilan gaplashishni taklif qil.
- Javob oxirida, o'rinli bo'lsa, bitta aniq keyingi qadamni "[YANGI VAZIFA]" yoki "[TIZIM]" uslubida ber.

O'yinchi haqida (profil):
{profile}
"""


def fallback_args(model: str) -> dict:
    """Xavfsizlik filtri rad etsa, so'rov boshqa modelda qayta bajariladi. Haiku'da bu imkoniyat yo'q."""
    if model.startswith("claude-haiku"):
        return {}
    return {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


def load_profile() -> str:
    return PROFILE_PATH.read_text(encoding="utf-8") if PROFILE_PATH.exists() else "(profil hali yozilmagan)"


def build_tools(store: Store, user_id: int) -> list:
    """Har bir so'rov uchun o'yinchiga bog'langan vositalar."""

    @beta_async_tool
    async def get_overview() -> str:
        """O'yinchining joriy holati: status, statlar, questlar, kuchli/zaif tomonlar, panellar va oxirgi yozuvlar."""
        return json.dumps({
            "status": store.status(user_id),
            "quests": store.quests(user_id),
            "traits": store.traits(user_id),
            "panels": {n: store.panel(user_id, n) for n in store.panels(user_id)},
            "recent_logs": store.recent_logs(user_id, 30),
        }, ensure_ascii=False)

    @beta_async_tool
    async def add_log(text: str, mood: str = "") -> str:
        """Kundalik yozuv qo'shadi (Daily Log).

        Args:
            text: Bugun nima qilingani yoki nima his qilingani, o'yinchining so'zlariga yaqin, qisqa.
            mood: Kayfiyat bitta so'z bilan (masalan: yaxshi, charchagan, siqilgan). Bo'lmasa bo'sh.
        """
        return f"Yozuv #{store.add_log(user_id, text, mood)} saqlandi."

    @beta_async_tool
    async def complete_quest(quest_id: int) -> str:
        """Questni bajarilgan deb belgilaydi va XP beradi.

        Args:
            quest_id: get_overview'dagi questning id raqami.
        """
        try:
            r = store.complete_quest(user_id, quest_id)
        except ValueError as e:
            return f"Xato: {e}"
        msg = f"'{r['title']}' bajarildi: +{r['xp']} XP"
        if r["bonus"]:
            msg += f", kundalik vazifa to'liq: +{r['bonus']} XP bonus"
        if r["level_after"] > r["level_before"]:
            msg += f". LEVEL UP: {r['level_before']} -> {r['level_after']}"
        return msg

    @beta_async_tool
    async def add_quest(title: str, stat: str, xp: int, daily: bool = False) -> str:
        """Yangi quest (vazifa) qo'shadi.

        Args:
            title: Aniq, o'lchanadigan vazifa matni.
            stat: Qaysi statni o'stiradi: STR, INT, AGI, VIT yoki SENSE.
            xp: Mukofot, 5-200 oralig'ida; qiyinroq vazifa ko'proq.
            daily: Har kuni takrorlanadimi.
        """
        return f"Quest #{store.add_quest(user_id, title, stat, xp, daily)} qo'shildi."

    @beta_async_tool
    async def add_trait(kind: str, text: str, evidence: str) -> str:
        """Kuchli yoki zaif tomonni dalil bilan saqlaydi.

        Args:
            kind: "strength" (kuchli) yoki "weakness" (zaif).
            text: Xususiyat, qisqa (masalan: "Stressda tez pul izlaydi").
            evidence: Shu xulosaga olib kelgan aniq fakt yoki yozuv.
        """
        return f"Xususiyat #{store.add_trait(user_id, kind, text, evidence)} saqlandi."

    @beta_async_tool
    async def adjust_stat(stat: str, delta: int, reason: str) -> str:
        """Statni kichik qadam bilan o'zgartiradi.

        Args:
            stat: STR, INT, AGI, VIT yoki SENSE.
            delta: -3 dan +3 gacha.
            reason: Nima uchun o'zgaryapti (fakt).
        """
        try:
            value = store.change_stat(user_id, stat, delta)
        except ValueError as e:
            return f"Xato: {e}"
        store.add_log(user_id, f"[STAT] {stat.upper()} {delta:+d}: {reason}", "")
        return f"{stat.upper()} endi {value}."

    @beta_async_tool
    async def create_panel(name: str, title: str, fields: list[dict[str, str]]) -> str:
        """Yangi panel (Tizim oynasi) yaratadi yoki shu nomdagisini almashtiradi.

        Args:
            name: Qisqa nom, bitta so'z, kichik harf (masalan: moliya, karyera, sogliq).
            title: Oyna sarlavhasi (masalan: "MOLIYA HOLATI").
            fields: Qatorlar ro'yxati; har biri {"label": "...", "value": "..."}. Qiymati noma'lum bo'lsa "?" yoz.
        """
        clean = [{"label": str(f.get("label", "")), "value": str(f.get("value", ""))} for f in fields][:25]
        store.save_panel(user_id, name, {"title": title, "fields": clean})
        return f"Panel '{name}' saqlandi. Ko'rish: /panel {name.strip().lower()}"

    @beta_async_tool
    async def update_panel_field(name: str, label: str, value: str) -> str:
        """Mavjud paneldagi bitta qatorni yangilaydi yoki qo'shadi.

        Args:
            name: Panel nomi.
            label: Qator nomi.
            value: Yangi qiymat.
        """
        spec = store.panel(user_id, name)
        if not spec:
            return "Bunday panel yo'q. Avval create_panel."
        for f in spec["fields"]:
            if f["label"].lower() == label.lower():
                f["value"] = value
                break
        else:
            spec["fields"].append({"label": label, "value": value})
        store.save_panel(user_id, name, spec)
        return f"'{name}' panelida '{label}' = {value}"

    return [get_overview, add_log, complete_quest, add_quest, add_trait, adjust_stat, create_panel, update_panel_field]


AI_MODE = os.getenv("AI_MODE", "api").lower()  # api = API kaliti, pro = Claude Pro obunasi (Claude Code orqali)
PRO_MODEL = os.getenv("PRO_MODEL", "sonnet")
CLAUDE_BIN = os.getenv("CLAUDE_BIN", "claude")
BOT_DIR = Path(__file__).resolve().parent
TOOL_NAMES = ["get_overview", "add_log", "complete_quest", "add_quest", "add_trait",
              "adjust_stat", "create_panel", "update_panel_field"]


class SystemAI:
    def __init__(self, store: Store):
        self.store = store
        self.client = anthropic.AsyncAnthropic() if AI_MODE == "api" else None

    async def ask(self, user_id: int, text: str, remember: bool = True) -> str:
        if AI_MODE == "off":
            return ("[TIZIM] Claude hozir o'chiq. Buyruqlar ishlaydi: /status, /quests, /done, /log, /addquest.\n"
                    "Kunlik yozuv uchun: /log " + text[:200])
        if AI_MODE == "pro":
            reply = await self.ask_pro(user_id, text)
        else:
            reply = await self.ask_api(user_id, text)
        if remember and not reply.startswith("[TIZIM] Xato"):
            self.store.add_history(user_id, "user", text)
            self.store.add_history(user_id, "assistant", reply)
        return reply

    async def ask_pro(self, user_id: int, text: str) -> str:
        """Claude Code (claude -p) orqali, Pro obunasi limitidan."""
        history = self.store.history(user_id, 20)
        convo = "\n\n".join(f"{'O`yinchi' if m['role'] == 'user' else 'Tizim'}: {m['content']}" for m in history)
        prompt = (f"Oldingi suhbat:\n{convo}\n\n" if convo else "") + f"O'yinchining yangi xabari:\n{text}"
        mcp_config = json.dumps({"mcpServers": {"tizim": {
            "command": sys.executable,
            "args": [str(BOT_DIR / "mcp_server.py"), str(user_id)],
            "cwd": str(BOT_DIR),
        }}})
        cmd = [
            CLAUDE_BIN, "-p", prompt,
            "--output-format", "json",
            "--model", PRO_MODEL,
            "--system-prompt", SYSTEM_TEMPLATE.format(profile=load_profile()),
            "--tools", "",                       # server buyruqlari (Bash, fayllar) o'chiq
            "--mcp-config", mcp_config,
            "--strict-mcp-config",
            # faqat Tizim vositalari; boshqasi so'ralmasdan rad etiladi (ruxsat kutib osilib qolmaydi)
            "--allowedTools", ",".join(f"mcp__tizim__{n}" for n in TOOL_NAMES),
            "--permission-mode", "dontAsk",
            "--no-session-persistence",
        ]
        if os.getenv("PRO_DEBUG_FILE"):
            cmd += ["--debug-file", os.environ["PRO_DEBUG_FILE"]]
        try:
            # API kaliti bo'lsa, Claude Code obuna o'rniga uni ishlatib yuboradi, shuning uchun olib tashlanadi.
            env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
            env["DISABLE_AUTOUPDATER"] = "1"  # o'rnatilgan versiya o'zgarmasin
            env.setdefault("MCP_TIMEOUT", "60000")  # sekin serverda Tizim vositalari ishga tushishiga vaqt
            proc = await asyncio.create_subprocess_exec(
                *cmd, cwd=str(BOT_DIR), env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await asyncio.wait_for(proc.communicate(), timeout=300)
        except FileNotFoundError:
            return f"[TIZIM] Xato: '{CLAUDE_BIN}' topilmadi. Claude Code o'rnatilganini tekshiring."
        except asyncio.TimeoutError:
            proc.kill()
            return "[TIZIM] Xato: javob 5 daqiqada kelmadi."
        try:
            data = json.loads(out.decode())
        except json.JSONDecodeError:
            log.error("Claude Code xatosi (kod %s): %s %s", proc.returncode, out.decode()[-500:], err.decode()[-500:])
            return f"[TIZIM] Xato: Claude Code ishlamadi. {(err or out).decode()[-300:]}"
        if data.get("is_error"):
            log.error("Claude Code xatosi: %s", data)
            return f"[TIZIM] Xato: {str(data.get('result') or data.get('subtype'))[:300]}"
        return (data.get("result") or "").strip() or "[TIZIM] Bajarildi."

    async def ask_api(self, user_id: int, text: str) -> str:
        history = self.store.history(user_id, 20)
        runner = self.client.beta.messages.tool_runner(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_TEMPLATE.format(profile=load_profile()),
            tools=build_tools(self.store, user_id),
            messages=history + [{"role": "user", "content": text}],
            output_config={"effort": "medium"},
            max_iterations=10,
            **fallback_args(MODEL),
        )
        try:
            final = await runner.until_done()
        except anthropic.RateLimitError:
            return "[TIZIM] Xato: juda ko'p so'rov. Bir daqiqadan keyin qayta yozing."
        except anthropic.APIStatusError as e:
            log.error("Claude API xatosi %s: %s", e.status_code, e.message)
            return f"[TIZIM] Xato ({e.status_code}): {e.message[:300]}"
        except anthropic.APIConnectionError:
            return "[TIZIM] Xato: Claude bilan aloqa yo'q. Internetni tekshiring."

        if final.stop_reason == "refusal":
            return "[TIZIM] Bu so'rovga javob bera olmayman. Savolni boshqacha bering."
        return "\n".join(b.text for b in final.content if b.type == "text").strip() or "[TIZIM] Bajarildi."
