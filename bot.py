#!/usr/bin/env python3
"""
Telegram Bot for tracking USD/IRR and EUR/IRR exchange rates.
Fetches rates from multiple Iranian sources every 3 hours.
"""

import asyncio
import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

# ─── Load environment ───
load_dotenv()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_CHAT_ID = os.getenv("ALLOWED_CHAT_ID")  # Optional: restrict to one chat

# ─── Paths ───
BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "currency_data.json"
LOG_FILE = BASE_DIR / "currency_bot.log"

# ─── Logging ───
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# ─── Constants ───
IRAN_TZ = "Asia/Tehran"
FETCH_INTERVAL_HOURS = 3

# ─── Data Classes ───
@dataclass
class CurrencyRate:
    source: str           # source key: tgju, alan, bitpin
    source_name: str      # display name
    currency: str         # "usd" or "eur"
    price: int            # price in Rials (integer)
    timestamp: str        # ISO format with timezone

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CurrencyRate":
        return cls(**data)


@dataclass
class CurrencyData:
    rates: List[CurrencyRate]
    last_update: str

    def to_dict(self) -> dict:
        return {
            "rates": [r.to_dict() for r in self.rates],
            "last_update": self.last_update,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CurrencyData":
        return cls(
            rates=[CurrencyRate.from_dict(r) for r in data.get("rates", [])],
            last_update=data.get("last_update", ""),
        )

    def get_latest_for_currency(self, currency: str) -> List[CurrencyRate]:
        """Get all rates for a currency, sorted newest first."""
        rates = [r for r in self.rates if r.currency == currency]
        rates.sort(key=lambda x: x.timestamp, reverse=True)
        return rates

    def get_latest_overall(self, currency: str) -> Optional[CurrencyRate]:
        """Get the single most recent rate for a currency."""
        rates = self.get_latest_for_currency(currency)
        return rates[0] if rates else None


# ─── Currency Scraper ───
class CurrencyScraper:
    """Scrapes currency rates from multiple Iranian sources."""

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            },
            follow_redirects=True,
        )

    async def close(self):
        await self.client.aclose()

    @staticmethod
    def _normalize_price(text: str) -> Optional[int]:
        """Convert Persian/Arabic digits and formatted text to integer Rials."""
        if not text:
            return None

        # Persian and Arabic digits to ASCII
        persian = "۰۱۲۳۴۵۶۷۸۹"
        arabic = "٠١٢٣٤٥٦٧٨٩"
        trans = str.maketrans(persian + arabic, "0123456789" * 2)

        text = text.translate(trans)
        text = text.replace(",", "").replace("،", "").strip()

        numbers = re.findall(r"\d+", text)
        if not numbers:
            return None

        try:
            return int("".join(numbers))
        except ValueError:
            return None

    async def fetch_tgju(self) -> List[CurrencyRate]:
        """Fetch USD and EUR from TGJU.org."""
        rates = []
        now = datetime.now().astimezone().isoformat()

        try:
            # USD
            resp = await self.client.get("https://www.tgju.org/profile/price_dollar_rl")
            soup = BeautifulSoup(resp.text, "lxml")

            usd_price = None
            for sel in [".price-value", ".price", ".text-left.price", "td.price", "span.price"]:
                elem = soup.select_one(sel)
                if elem:
                    usd_price = self._normalize_price(elem.get_text())
                    if usd_price and usd_price > 10000:
                        break

            # EUR
            resp = await self.client.get("https://www.tgju.org/profile/price_eur")
            soup = BeautifulSoup(resp.text, "lxml")

            eur_price = None
            for sel in [".price-value", ".price", ".text-left.price", "td.price", "span.price"]:
                elem = soup.select_one(sel)
                if elem:
                    eur_price = self._normalize_price(elem.get_text())
                    if eur_price and eur_price > 10000:
                        break

            if usd_price:
                rates.append(CurrencyRate(
                    source="tgju",
                    source_name="TGJU.org",
                    currency="usd",
                    price=usd_price,
                    timestamp=now,
                ))
            if eur_price:
                rates.append(CurrencyRate(
                    source="tgju",
                    source_name="TGJU.org",
                    currency="eur",
                    price=eur_price,
                    timestamp=now,
                ))

        except Exception as e:
            logger.error(f"TGJU fetch error: {e}")

        return rates

    async def fetch_alanchand(self) -> List[CurrencyRate]:
        """Fetch USD and EUR from AlanChand.com."""
        rates = []
        now = datetime.now().astimezone().isoformat()

        try:
            # USD
            resp = await self.client.get("https://alanchand.com/currencies-price/usd")
            usd_price = None
            eur_price = None

            # Extract from JSON-LD schema
            price_match = re.search(r'"price":"([0-9]+)"', resp.text)
            if price_match:
                usd_price = int(price_match.group(1))

            # EUR
            resp = await self.client.get("https://alanchand.com/currencies-price/eur")
            price_match = re.search(r'"price":"([0-9]+)"', resp.text)
            if price_match:
                eur_price = int(price_match.group(1))

            if usd_price and usd_price > 10000:
                rates.append(CurrencyRate(
                    source="alanchand",
                    source_name="AlanChand.com",
                    currency="usd",
                    price=usd_price,
                    timestamp=now,
                ))
            if eur_price and eur_price > 10000:
                rates.append(CurrencyRate(
                    source="alanchand",
                    source_name="AlanChand.com",
                    currency="eur",
                    price=eur_price,
                    timestamp=now,
                ))

        except Exception as e:
            logger.error(f"AlanChand fetch error: {e}")

        return rates

    async def fetch_all(self) -> List[CurrencyRate]:
        """Fetch from all sources concurrently."""
        results = await asyncio.gather(
            self.fetch_tgju(),
            self.fetch_alanchand(),
            return_exceptions=True,
        )

        all_rates = []
        for result in results:
            if isinstance(result, list):
                all_rates.extend(result)
            elif isinstance(result, Exception):
                logger.error(f"Fetch error: {result}")

        return all_rates


# ─── Storage ───
class CurrencyStorage:
    """Handles persistence of currency data to JSON file."""

    def __init__(self, file_path: Path):
        self.file_path = file_path

    def load(self) -> CurrencyData:
        if not self.file_path.exists():
            return CurrencyData(rates=[], last_update="")

        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return CurrencyData.from_dict(data)
        except Exception as e:
            logger.error(f"Load error: {e}")
            return CurrencyData(rates=[], last_update="")

    def save(self, data: CurrencyData):
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Save error: {e}")

    def add_rates(self, new_rates: List[CurrencyRate]):
        data = self.load()
        data.rates.extend(new_rates)
        data.last_update = datetime.now().astimezone().isoformat()
        # Keep last 1000 entries
        if len(data.rates) > 1000:
            data.rates = data.rates[-1000:]
        self.save(data)


# ─── Formatting Helpers ───
def format_price(price: int) -> str:
    """Format integer price with thousand separators (Persian style)."""
    return f"{price:,}".replace(",", "،")


def format_timestamp(ts: str) -> str:
    """Format ISO timestamp to Persian date/time."""
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y/%m/%d ساعت %H:%M:%S")
    except Exception:
        return ts


def get_currency_emoji(currency: str) -> str:
    return "💵" if currency == "usd" else "💶"

def get_currency_name(currency: str) -> str:
    return "دلار (USD)" if currency == "usd" else "یورو (EUR)"


# ─── Main Bot Class ───
class CurrencyBot:
    def __init__(self):
        self.scraper = CurrencyScraper()
        self.storage = CurrencyStorage(DATA_FILE)
        self.scheduler = AsyncIOScheduler(timezone=IRAN_TZ)
        self.application: Optional[Application] = None

    async def start(self):
        if not TELEGRAM_BOT_TOKEN:
            raise ValueError("TELEGRAM_BOT_TOKEN environment variable not set")

        # Build application
        self.application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

        # Add handlers
        self.application.add_handler(CommandHandler("start", self.cmd_start))
        self.application.add_handler(CommandHandler("help", self.cmd_help))
        self.application.add_handler(CommandHandler("price", self.cmd_price))
        self.application.add_handler(CommandHandler("usd", self.cmd_usd))
        self.application.add_handler(CommandHandler("eur", self.cmd_eur))
        self.application.add_handler(CommandHandler("sources", self.cmd_sources))
        self.application.add_handler(CommandHandler("update", self.cmd_update))
        self.application.add_handler(CallbackQueryHandler(self.on_callback))

        # Schedule periodic updates
        self.scheduler.add_job(
            self.scheduled_update,
            IntervalTrigger(hours=FETCH_INTERVAL_HOURS),
            id="currency_update",
            name="Fetch currency rates every 3 hours",
            replace_existing=True,
        )
        self.scheduler.start()

        # Initial fetch
        await self.scheduled_update()

        logger.info("Bot started successfully")
        await self.application.run_polling(allowed_updates=Update.ALL_TYPES)

    async def stop(self):
        self.scheduler.shutdown()
        await self.scraper.close()
        if self.application:
            await self.application.shutdown()

    # ─── Authorization ───
    def _is_authorized(self, update: Update) -> bool:
        if not ALLOWED_CHAT_ID:
            return True  # No restriction
        chat_id = str(update.effective_chat.id)
        return chat_id == ALLOWED_CHAT_ID

    def _require_auth(self, update: Update) -> bool:
        if not self._is_authorized(update):
            if update.message:
                asyncio.create_task(update.message.reply_text("⛔ شما مجاز به استفاده از این ربات نیستید."))
            elif update.callback_query:
                asyncio.create_task(update.callback_query.answer("⛔ غیرمجاز", show_alert=True))
            return False
        return True

    # ─── Command Handlers ───
    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return

        keyboard = [
            [
                InlineKeyboardButton("💵 دلار (USD)", callback_data="show_usd"),
                InlineKeyboardButton("💶 یورو (EUR)", callback_data="show_eur"),
            ],
            [
                InlineKeyboardButton("📊 همه نرخ‌ها", callback_data="show_all"),
                InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh"),
            ],
            [
                InlineKeyboardButton("📋 مأخذ‌ها", callback_data="show_sources"),
            ],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        text = (
            "🤖 <b>ربات رصد نرخ ارز</b>\n\n"
            "این ربات هر ۳ ساعت یکبار نرخ دلار و یورو را از مأخذ‌های معتبر ایرانی بررسی می‌کند.\n\n"
            "دکمه‌های زیر را برای مشاهده نرخ‌ها استفاده کنید:"
        )

        if update.message:
            await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="HTML")
        elif update.callback_query:
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="HTML")

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return

        text = (
            "📖 <b>راهنمای ربات</b>\n\n"
            "<b>دستورات:</b>\n"
            "/start - منوی اصلی\n"
            "/price - نمایش همه نرخ‌ها\n"
            "/usd - نرخ دلار\n"
            "/eur - نرخ یورو\n"
            "/sources - اطلاعات مأخذ‌ها\n"
            "/update - принуدية به‌روزرسانی\n"
            "/help - این راهنما\n\n"
            "<b>دکمه‌های شیشه‌ای:</b>\n"
            "• 💵 دلار - نرخ دلار از همه مأخذ‌ها\n"
            "• 💶 یورو - نرخ یورو از همه مأخذ‌ها\n"
            "• 📊 همه نرخ‌ها - نمایش کامل\n"
            "• 🔄 به‌روزرسانی - واکشی فوری\n"
            "• 📋 مأخذ‌ها - لیست سایت‌های مأخذ"
        )
        await update.message.reply_text(text, parse_mode="HTML")

    async def cmd_price(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return
        await self._show_all_rates(update.message)

    async def cmd_usd(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return
        await self._show_currency_rates(update.message, "usd")

    async def cmd_eur(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return
        await self._show_currency_rates(update.message, "eur")

    async def cmd_sources(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return
        await self._show_sources(update.message)

    async def cmd_update(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._require_auth(update):
            return

        msg = await update.message.reply_text("🔄 در حال به‌روزرسانی نرخ‌ها...")
        await self.scheduled_update()
        await msg.edit_text("✅ نرخ‌ها با موفقیت به‌روزرسانی شدند.")
        await self._show_all_rates(update.message)

    # ─── Callback Handler ───
    async def on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()

        if not self._require_auth(update):
            return

        data = query.data

        if data == "show_usd":
            await self._show_currency_rates(query.message, "usd", edit=True)
        elif data == "show_eur":
            await self._show_currency_rates(query.message, "eur", edit=True)
        elif data == "show_all":
            await self._show_all_rates(query.message, edit=True)
        elif data == "refresh":
            await query.edit_message_text("🔄 در حال به‌روزرسانی...")
            await self.scheduled_update()
            await self._show_all_rates(query.message, edit=True)
        elif data == "show_sources":
            await self._show_sources(query.message, edit=True)

    # ─── Display Methods ───
    async def _show_all_rates(self, message, edit: bool = False):
        data = self.storage.load()

        usd_rates = data.get_latest_for_currency("usd")
        eur_rates = data.get_latest_for_currency("eur")

        text = "📊 <b>نرخ‌های لحظه‌ای ارز</b>\n\n"

        # USD Section
        text += "💵 <b>دلار (USD)</b>\n"
        if usd_rates:
            for rate in usd_rates:
                text += f"  • {rate.source_name}: <b>{format_price(rate.price)}</b> ریال\n"
                text += f"    ⏰ {format_timestamp(rate.timestamp)}\n"
        else:
            text += "  داده‌ای موجود نیست\n"

        text += "\n"

        # EUR Section
        text += "💶 <b>یورو (EUR)</b>\n"
        if eur_rates:
            for rate in eur_rates:
                text += f"  • {rate.source_name}: <b>{format_price(rate.price)}</b> ریال\n"
                text += f"    ⏰ {format_timestamp(rate.timestamp)}\n"
        else:
            text += "  داده‌ای موجود نیست\n"

        text += f"\n🕐 آخرین به‌روزرسانی: {format_timestamp(data.last_update) if data.last_update else 'هرگز'}"

        # Keyboard
        keyboard = [
            [
                InlineKeyboardButton("💵 دلار", callback_data="show_usd"),
                InlineKeyboardButton("💶 یورو", callback_data="show_eur"),
            ],
            [
                InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh"),
                InlineKeyboardButton("📋 مأخذ‌ها", callback_data="show_sources"),
            ],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        if edit:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode="HTML")
        else:
            await message.reply_text(text, reply_markup=reply_markup, parse_mode="HTML")

    async def _show_currency_rates(self, message, currency: str, edit: bool = False):
        data = self.storage.load()
        rates = data.get_latest_for_currency(currency)

        emoji = get_currency_emoji(currency)
        name = get_currency_name(currency)

        text = f"{emoji} <b>نرخ {name} از تمام مأخذ‌ها</b>\n\n"

        if rates:
            for rate in rates:
                text += f"• <b>{rate.source_name}</b>\n"
                text += f"  💰 <b>{format_price(rate.price)}</b> ریال\n"
                text += f"  ⏰ {format_timestamp(rate.timestamp)}\n\n"
        else:
            text += "داده‌ای موجود نیست. دکمه 🔄 را بزنید."

        text += f"🕐 آخرین به‌روزرسانی کل: {format_timestamp(data.last_update) if data.last_update else 'هرگز'}"

        # Keyboard
        other = "eur" if currency == "usd" else "usd"
        other_emoji = get_currency_emoji(other)
        other_name = get_currency_name(other)

        keyboard = [
            [
                InlineKeyboardButton(f"{other_emoji} {other_name}", callback_data=f"show_{other}"),
                InlineKeyboardButton("📊 همه نرخ‌ها", callback_data="show_all"),
            ],
            [
                InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh"),
                InlineKeyboardButton("📋 مأخذ‌ها", callback_data="show_sources"),
            ],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        if edit:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode="HTML")
        else:
            await message.reply_text(text, reply_markup=reply_markup, parse_mode="HTML")

    async def _show_sources(self, message, edit: bool = False):
        text = (
            "📋 <b>مأخذ‌های داده</b>\n\n"
            "ربات از ۳ سایت معتبر ایرانی نرخ ارز را واکشی می‌کند:\n\n"
            "1️⃣ <b>TGJU.org</b>\n"
            "   مرجع بورس، طلا و ارز ایران\n"
            "   🌐 https://www.tgju.org\n\n"
            "2️⃣ <b>AlanChand.com</b>\n"
            "   سایت مقایسه قیمت و ارز\n"
            "   🌐 https://www.alanchand.com\n\n"
            "3️⃣ <b>Bitpin.ir</b>\n"
            "   صرافی ارز دیجیتال معتبر (API)\n"
            "   🌐 https://bitpin.ir\n\n"
            "⚠️ <b>نکته:</b> نرخ‌ها فقط برای اطلاع‌رسانی هستند و ممکن است با نرخ‌های لحظه‌ای صرافی‌ها متفاوت باشند."
        )

        keyboard = [[InlineKeyboardButton("🔙 بازگشت", callback_data="show_all")]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        if edit:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode="HTML")
        else:
            await message.reply_text(text, reply_markup=reply_markup, parse_mode="HTML")

    # ─── Scheduled Update ───
    async def scheduled_update(self):
        """Fetch rates from all sources and store them."""
        logger.info("Starting scheduled currency fetch...")
        try:
            rates = await self.scraper.fetch_all()
            if rates:
                self.storage.add_rates(rates)
                logger.info(f"Fetched {len(rates)} rates from {len(set(r.source for r in rates))} sources")
            else:
                logger.warning("No rates fetched from any source")
        except Exception as e:
            logger.error(f"Scheduled update failed: {e}")


# ─── Entry Point ───
async def main():
    bot = CurrencyBot()
    try:
        await bot.start()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot error: {e}")
    finally:
        await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())