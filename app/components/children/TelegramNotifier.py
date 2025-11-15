"""Асинхронная отправка уведомления о листинге в Telegram через pyTelegramBotAPI.
Используется для информирования о результате обработки каждого сообщения."""

import asyncio
from typing import Dict, Any, Optional
import os
from dotenv import load_dotenv
from telebot.async_telebot import AsyncTeleBot
from logger import get_logger


load_dotenv()


def _to_float(value: Any) -> float:
    """Пытается привести значение к float, иначе возвращает 0.0 (для устойчивости)."""
    try:
        if value is None:
            return 0.0
        return float(value)
    except Exception:
        return 0.0


def _ensure_str(value: Any) -> str:
    """Возвращает строковое представление значения; если None — пустая строка."""
    return "" if value is None else str(value)


def _first_non_empty(*values: Any) -> str:
    """Возвращает первое непустое строковое значение из набора аргументов."""
    for v in values:
        s = _ensure_str(v).strip()
        if s:
            return s
    return ""


def _format_text(listing: Dict[str, Any]) -> str:
    """Формирует человекочитаемый текст уведомления в формате из примера (HTML)."""
    listing_data = listing.get("listing_data", {}) if isinstance(listing.get("listing_data"), dict) else {}

    # Что: извлекаем ID объявления
    # Зачем: показать кликабельный ID и ссылку
    number = _first_non_empty(
        listing.get("number"),
        listing.get("listing_id"),
        listing_data.get("number"),
    )
    link = f"https://www.ebay.com/itm/{number}" if number else "https://www.ebay.com"

    # Что: извлекаем артикул и бренд
    # Зачем: отобразить ключевые атрибуты
    matched_article = _first_non_empty(
        listing.get("matched_article"),
        (listing.get("matched_articles") or [None])[0] if isinstance(listing.get("matched_articles"), list) else None,
        listing.get("article"),
        listing.get("query_article"),
        listing_data.get("query"),
    )

    brand_raw = listing.get("matched_brand")
    if not brand_raw:
        brand_val = listing_data.get("Brand")
        if isinstance(brand_val, list):
            brand_raw = ", ".join(map(_ensure_str, brand_val))
        else:
            brand_raw = brand_val
    brand = _ensure_str(brand_raw)

    # Что: цены
    # Зачем: показать без округления, как есть
    price_wo = _first_non_empty(
        listing.get("price_without_delivery"),
        listing_data.get("price_without_delivery"),
        listing.get("price"),
        listing_data.get("price"),
    )
    delivery = _first_non_empty(
        listing.get("delivery_price"),
        listing_data.get("delivery_price"),
    )

    # Что: считаем цену с доставкой = price_without_delivery + delivery
    # Зачем: итоговая стоимость по требованию
    total = _to_float(price_wo) + _to_float(delivery)

    title = _first_non_empty(listing_data.get("title"), listing.get("title"))

    # HTML с кликабельным ID и ссылкой
    text = (
        "Оповещение: найдено объявление\n"
        f"ID: <a href=\"{link}\">{_ensure_str(number)}</a>\n"
        f"Ссылка: <a href=\"{link}\">{link}</a>\n"
        f"Арт  {_ensure_str(matched_article)}\n"
        f"Бренд: {brand}\n"
        f"Цена без доставки: {_ensure_str(price_wo)} USD\n"
        f"Доставка: {_ensure_str(delivery)} USD\n"
        f"Цена с доставкой: {total} USD\n"
        f"Заголовок: {title}"
    )

    return text


async def run(listing: Dict[str, Any], chat_id: Optional[str] = None, token: Optional[str] = None) -> Dict[str, Any]:
    """Асинхронно отправляет уведомление; на ошибках — логирует и возвращает статус."""
    logger = get_logger(__name__)
    bot: Optional[AsyncTeleBot] = None

    try:
        # Что: читаем токен и чат
        # Зачем: настройки из .env по KISS
        token = token or os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
        chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")

        if not token or not chat_id:
            logger.error("TelegramNotifier: отсутствует TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID")
            return {"sent": False, "reason": "missing_credentials"}

        # Что: формируем текст
        # Зачем: единый формат вывода
        text = _format_text(listing)

        # Что: отправляем сообщение
        # Зачем: уведомление о результате
        bot = AsyncTeleBot(token)
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True)
        logger.info("TelegramNotifier: отправлено успешно")
        return {"sent": True}

    except Exception as e:
        logger.error(f"TelegramNotifier: ошибка отправки — {e}")
        return {"sent": False, "reason": "exception", "error": str(e)}
    finally:
        if bot:
            try:
                await bot.close_session()
            except Exception as close_exc:
                logger.warning(f"TelegramNotifier: не удалось закрыть сессию — {close_exc}")


def run_sync(listing: Dict[str, Any], chat_id: Optional[str] = None, token: Optional[str] = None) -> Dict[str, Any]:
    """Синхронная обёртка (идемпотентна), совместима с сигнатурой run()."""
    return asyncio.run(run(listing, chat_id=chat_id, token=token))
