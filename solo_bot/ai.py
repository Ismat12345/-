"""Claude bilan suhbat: "Tizim" o'yinchining ma'lumotlarini vositalar (tools) orqali o'qiydi va yangilaydi."""
import json
import logging
import os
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


class SystemAI:
    def __init__(self, store: Store):
        self.store = store
        self.client = anthropic.AsyncAnthropic()  # ANTHROPIC_API_KEY muhit o'zgaruvchisidan

    async def ask(self, user_id: int, text: str, remember: bool = True) -> str:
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
            return "[TIZIM] Juda ko'p so'rov. Bir daqiqadan keyin qayta yozing."
        except anthropic.APIStatusError as e:
            log.error("Claude API xatosi %s: %s", e.status_code, e.message)
            return f"[TIZIM] Claude xatosi ({e.status_code}): {e.message[:300]}"
        except anthropic.APIConnectionError:
            return "[TIZIM] Claude bilan aloqa yo'q. Internetni tekshiring."

        if final.stop_reason == "refusal":
            return "[TIZIM] Bu so'rovga javob bera olmayman. Savolni boshqacha bering."
        reply = "\n".join(b.text for b in final.content if b.type == "text").strip() or "[TIZIM] Bajarildi."
        if remember:
            self.store.add_history(user_id, "user", text)
            self.store.add_history(user_id, "assistant", reply)
        return reply
