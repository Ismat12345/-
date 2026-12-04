# ⚔️ TIZIM — Solo Leveling uslubidagi Telegram bot

Shaxsiy o'sish uchun bot: kundalik vazifalar, level va XP, statlar, kuchli va zaif tomonlar tahlili, o'zingiz qo'shadigan panellar. Oddiy xabar yozsangiz, **Claude** "Tizim" sifatida javob beradi va yozuvlaringizni o'zi saqlaydi.

## Qanday ishlaydi

```
Siz (Telegram) ──► bot.py ──► buyruq bo'lsa: SQLite'dan o'qiydi/yozadi
                          └─► oddiy xabar bo'lsa: ai.py ──► Claude
                                                     │
                                Claude vositalari ◄──┘  (get_overview, add_log, complete_quest,
                                (SQLite'ga yozadi)       add_quest, add_trait, adjust_stat,
                                                         create_panel, update_panel_field)
```

- **Level / XP:** har bir quest XP beradi. Kundalik 5 ta vazifa to'liq bajarilsa, +40 XP bonus. Keyingi darajaga `100 + 20 × (level − 1)` XP kerak.
- **Rank:** E (1) → D (10) → C (20) → B (35) → A (55) → S (80).
- **Statlar:** STR (sog'liq), INT (bilim), AGI (bajarish tezligi), VIT (moliya), SENSE (o'zini boshqarish). Bir statdagi har 5 ta bajarilgan quest uni +1 qiladi. Claude ham haqiqiy o'zgarishda −3..+3 qadam bilan o'zgartiradi.
- **Kuchli va zaif tomonlar** faqat dalil bilan saqlanadi: Claude qaysi yozuvdan xulosa chiqarganini yozib qo'yadi.
- **Ogohlantirishlar:** har kuni 07:00 da kundalik vazifa, 21:00 da bajarilmaganlar eslatmasi (Toshkent vaqti).
- Bot faqat `OWNER_TELEGRAM_ID` egasiga javob beradi. Boshqalarga jim turadi.

## Buyruqlar

| Buyruq | Nima qiladi |
|---|---|
| `/status` | Status oynasi: rank, level, XP, statlar, ketma-ket kunlar |
| `/quests` | Kundalik vazifa va maxsus questlar |
| `/done 3` | #3 questni bajarildi deb belgilash |
| `/addquest INT 50 MTCNA 1-modul` | Yangi quest: stat, XP, matn |
| `/log Bugun 1 soat Linux o'qidim` | Kundalik yozuv (Daily Log) |
| `/strong` · `/weak` | Kuchli · zaif tomonlar, dalillari bilan |
| `/analyze` | Claude barcha yozuvlarni tahlil qiladi, yangi xususiyat va questlar qo'shadi |
| `/newpanel Moliya: kredit, oylik, limit` | **Bitta buyruq bilan yangi panel.** Claude uni yaratadi va ma'lum qiymatlarni to'ldiradi |
| `/panels` · `/panel moliya` · `/delpanel moliya` | Panellar ro'yxati · ko'rish · o'chirish |
| `/forget 5` | #5 xususiyatni o'chirish |
| Oddiy xabar | Tizim (Claude) bilan suhbat. "Bugun 30 ta otjimaniya qildim, keyin siqildim" desangiz, o'zi yozadi, questni belgilaydi va tahlil qiladi |

Oddiy xabar bilan ham panelni o'zgartirish mumkin: *"Moliya panelida kredit qoldig'ini 14 mln qil."*

## O'rnatish (5 qadam)

1. **Telegram bot:** @BotFather → `/newbot` → tokenni oling. ID'ingizni @userinfobot'dan bilib oling.
2. **Claude kaliti:** [console.anthropic.com](https://console.anthropic.com) → API Keys → yangi kalit. Ishlatilgan hajmga qarab to'lanadi.
3. **Fayllar:**
   ```bash
   cd solo_bot
   python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cp .env.example .env              # ichiga token, ID va kalitni yozing
   cp profile.example.md profile.md  # o'zingiz haqingizda yozing
   ```
4. **Ishga tushirish:** `python bot.py`
5. Telegramda botga `/start` yozing.

`.env`, `profile.md` va `solo.db` git'ga yuklanmaydi (`.gitignore`), shaxsiy ma'lumotlaringiz faqat sizning kompyuteringizda qoladi.

**Doimiy ishlashi uchun:** bot kompyuter yoqiq turganda ishlaydi. 24/7 kerak bo'lsa, arzon VPS yoki Raspberry Pi'da `systemd` xizmati qilib ishga tushiring.

## Pro rejim (Claude Pro obunasi orqali)

`.env` da `AI_MODE=pro` bo'lsa, bot Claude'ga API kaliti emas, **Claude Code** (`claude -p`) orqali murojaat qiladi va Pro obunangiz limitidan foydalanadi. Tizim vositalari Claude Code'ga `mcp_server.py` (MCP server) orqali beriladi; Claude Code'ning serverdagi buyruq va fayl vositalari o'chirilgan (`--tools ""`), faqat Tizim vositalari ruxsat etilgan.

Kerak: Claude Code o'rnatilgan bo'lishi va `claude setup-token` bergan token `.env` dagi `CLAUDE_CODE_OAUTH_TOKEN` ga yozilishi. Limit claude.ai'dagi suhbatlaringiz bilan umumiy. Bot faqat egasiga javob beradi; uni boshqalarga ochmang.

Rejimni almashtirish: `.env` da `AI_MODE=api` yoki `AI_MODE=pro`, keyin `systemctl restart solobot`.

## Claude qanday ulangan

`ai.py` Anthropic Python SDK'ning **tool runner**'idan foydalanadi: Claude javob berishdan oldin kerakli vositalarni o'zi chaqiradi (holatni o'qiydi, yozuv qo'shadi, panel yaratadi), SDK esa siklni boshqaradi. Model `claude-opus-5-5` (`.env` dagi `CLAUDE_MODEL` bilan almashtirsa bo'ladi). Xavfsizlik filtri so'rovni rad etsa, server uni zaxira modelda avtomatik qayta bajaradi (`fallbacks="default"`). Suhbat tarixidan oxirgi 20 ta xabar yuboriladi.

**Xarajatni kamaytirish:** arzonroq model uchun `.env` ga `CLAUDE_MODEL=claude-sonnet-5-5` yozing.

## Yangi panel turini kod orqali qo'shish

Panel shunchaki JSON: `{"title": "...", "fields": [{"label": "...", "value": "..."}]}`. Yangi doimiy oyna (masalan, avtomatik hisoblanadigan "Hafta hisoboti") kerak bo'lsa, `bot.py` ga `render_...` funksiyasi va `CommandHandler` qo'shing. Claude ham bu panellarni `create_panel` / `update_panel_field` vositalari bilan yangilaydi.
