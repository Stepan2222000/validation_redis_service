"""
Description: Родительский компонент для управления чтением Redis Stream и вывода сообщений

Role: parent

Input:
- redis_host: str (хост Redis сервера)
- redis_port: int (порт Redis сервера) 
- redis_password: str (пароль для Redis, может быть None)
- stream_key: str (ключ Redis Stream)
- consumer_group: str (имя consumer group)
- consumer_name: str (имя consumer)
- debug: bool (режим отладки)

Output:
- None (работает бесконечно, выводит сообщения на экран)

Realization_parts:
1. Загрузка настроек валидации из .env файла
2. Создание asyncio.Queue для связи с daemon
3. Запуск SimpleRedisStreamDaemon в background task
4. Чтение сообщений из queue в основном цикле
5. Валидация каждого сообщения через MessageValidator
6. Вывод результатов валидации на экран
7. Обработка завершения работы

Uses: [[SimpleRedisStreamDaemon]] [[MessageValidator]]

Details:
- Координирует работу между daemon и выводом
- Использует asyncio для параллельной работы задач
"""

import asyncio
import logging
from typing import Optional
from dotenv import load_dotenv
import os
from logger import get_logger
from components.children.SimpleRedisStreamDaemon import run as daemon_run
from components.children.MessageValidator import run as validate_message
from components.children.DatabaseCacheLoader import run as cache_loader_run
from components.children.CacheSearchDaemon import run as cache_search_run
from components.children.BrandCacheLoader import run as brand_cache_loader_run
from components.children.PriceViewCacheLoader import run as price_view_cache_loader_run
from components.children.ShablonFirst import run as shablon_first_run
from components.children.TelegramNotifier import run as telegram_notify
import redis.asyncio as redis


async def run(redis_host: str, redis_port: int, redis_password: Optional[str],
              stream_key: str, consumer_group: str, consumer_name: str,
              db_host: str, db_port: int, db_name: str, db_user: str, db_password: str,
              debug: bool = False) -> None:
    """Запуск parent компонента для обработки Redis Stream"""
    logger = get_logger(__name__)
    
    # Загружаем настройки валидации из .env
    load_dotenv()
    required_fields = os.getenv('REQUIRED_FIELDS', '').split(',')
    article_fields = os.getenv('ARTICLE_FIELDS', '').split(',') 
    brand_fields = os.getenv('BRAND_FIELDS', '').split(',')
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'  # Режим чистого вывода
    
    # ANSI цвета для терминала
    GREEN = '\033[92m' if clean_output else ''
    RED = '\033[91m' if clean_output else ''
    YELLOW = '\033[93m' if clean_output else ''
    RESET = '\033[0m' if clean_output else ''
    BOLD = '\033[1m' if clean_output else ''
    
    if debug and not clean_output:
        logger.info(f"Запуск MainParent: stream={stream_key}, group={consumer_group}")
        logger.info(f"Настройки валидации: required={required_fields}, articles={article_fields}, brands={brand_fields}")
    
    # Загрузка данных из БД в память перед запуском daemon  
    if not clean_output:
        logger.info("Загружаю данные из PostgreSQL в память...")
    try:
        cache_result = cache_loader_run(
            db_host=db_host,
            db_port=db_port,
            db_name=db_name,
            db_user=db_user,
            db_password=db_password,
            debug_mode=debug and not clean_output
        )
        if not clean_output:
            logger.info(f"Данные загружены: {cache_result['total_records']} записей за {cache_result['loading_time_seconds']}с")
        
        # Сохраняем загруженные данные для использования в других компонентах
        cache_data = cache_result["data"]  # Основные данные из БД для поиска
        
    except Exception as e:
        logger.error(f"Ошибка загрузки данных: {e}")
        raise
    
    # Что: подготавливаем параметры подключения к Price_view
    # Зачем: использовать один источник конфигурации из .env
    price_view_host = os.getenv('EBAY_ADMIN_HOST', 'localhost')
    price_view_port = int(os.getenv('EBAY_ADMIN_PORT', '5432'))
    price_view_name = os.getenv('EBAY_ADMIN_DB', 'postgres')
    price_view_user = os.getenv('EBAY_ADMIN_USER', 'postgres')
    price_view_password = os.getenv('EBAY_ADMIN_PASSWORD', 'root')
    
    if not clean_output:
        logger.info("Загружаю данные Price_view из PostgreSQL в память...")
    
    try:
        # Что: выполняем загрузку Price_view во внутренний кэш
        # Зачем: заранее иметь данные для поиска цен при обработке сообщений
        price_view_cache_result = price_view_cache_loader_run(
            db_host=price_view_host,
            db_port=price_view_port,
            db_name=price_view_name,
            db_user=price_view_user,
            db_password=price_view_password,
            smart_cache=cache_data,
            debug_mode=debug and not clean_output
        )
        price_view_cache_data = price_view_cache_result['data']
        cache_result['price_view_cache'] = price_view_cache_data
        if not clean_output:
            logger.info(
                "Данные Price_view загружены: %s записей за %ss",
                price_view_cache_result['total_records'],
                price_view_cache_result['loading_time_seconds']
            )
    except Exception as e:
        logger.error(f"Ошибка загрузки Price_view: {e}")
        raise
    
    # Загрузка данных брендов из локальной БД postgres в память
    if not clean_output:
        logger.info("Загружаю данные брендов из PostgreSQL в память...")
    
    # Загружаем параметры подключения для brand database из .env
    brand_db_host = os.getenv('BRAND_DB_HOST', 'localhost')
    brand_db_port = int(os.getenv('BRAND_DB_PORT', '5432'))
    brand_db_name = os.getenv('BRAND_DB_NAME', 'postgres')
    brand_db_user = os.getenv('BRAND_DB_USER', 'postgres')
    brand_db_password = os.getenv('BRAND_DB_PASSWORD', 'root')
    
    try:
        brand_cache_result = brand_cache_loader_run(
            db_host=brand_db_host,
            db_port=brand_db_port,
            db_name=brand_db_name, 
            db_user=brand_db_user,
            db_password=brand_db_password,
            debug_mode=debug and not clean_output
        )
        if not clean_output:
            logger.info(f"Данные брендов загружены: {brand_cache_result['total_records']} записей за {brand_cache_result['loading_time_seconds']}с")
        
        # Сохраняем загруженные данные брендов для использования в других компонентах
        brand_cache_data = brand_cache_result["data"]  # Данные брендов из БД для валидации
        
    except Exception as e:
        logger.error(f"Ошибка загрузки данных: {e}")
        raise
    
    notify_mode = os.getenv('TELEGRAM_NOTIFY_MODE', 'all').strip().lower()
    if notify_mode not in {'off', 'passed', 'all'}:
        notify_mode = 'all'

    # Создание клиента Redis для дедупликации уведомлений (KISS)
    dedupe_ttl = int(os.getenv('DEDUPE_TTL_SECONDS', '86400'))  # по умолчанию 1 день
    dedupe_client = redis.Redis(host=redis_host, port=redis_port, password=redis_password, decode_responses=True)

    # Лог для фикса первых и повторных объявлений перед дедупликацией
    dedupe_log_path = os.getenv('DEDUPE_TRACE_LOG', 'dedupe_trace.log')
    dedupe_logger = _get_dedupe_logger(dedupe_log_path)

    # Что: готовим отдельный лог результатов валидации
    # Зачем: фиксировать статус и причину обработки каждого сообщения
    validation_log_path = os.getenv('VALIDATION_RESULTS_LOG', 'validation_results.log')
    validation_logger = _get_validation_logger(validation_log_path)

    # Создание очереди для связи с daemon
    message_queue = asyncio.Queue()  # Для Redis Stream сообщений
    
    # Запуск daemon в background task
    daemon_task = asyncio.create_task(
        daemon_run(
            redis_host=redis_host,
            redis_port=redis_port,
            redis_password=redis_password,
            stream_key=stream_key,
            consumer_group=consumer_group,
            consumer_name=consumer_name,
            output_queue=message_queue,
            debug=debug
        )
    )
    
    logger.info("MainParent запущен, ожидаем сообщения...")
    
    # Счетчик прочитанных сообщений
    message_count = 0
    
    try:
        # Основной цикл чтения из queue и вывода на экран
        while True:
            # Получаем сообщение от daemon
            message = await message_queue.get()

            result_meta = _build_initial_log_entry(message)
            # Увеличиваем счетчик
            message_count += 1
            
            # Валидируем сообщение
            validated_result = validate_message(message, required_fields, article_fields, brand_fields)
            if not validated_result:
                result_meta["status"] = "validation_failed"
                result_meta["reason"] = "message_validator_returned_none"

            # Если валидация прошла успешно - ищем артикул в кэше
            if validated_result:
                # Дедупликация по номеру объявления: пропускаем повторные за TTL
                listing_id = validated_result.get("listing_id")
                result_meta["listing_id"] = listing_id or result_meta["listing_id"]
                result_meta["query_article"] = validated_result.get("query_article")
                result_meta["brand_field_values"] = validated_result.get("brand_field_values")
                result_meta["article_field_values"] = validated_result.get("article_field_values")
                if listing_id:
                    key = f"dedupe:listing:{listing_id}"
                    is_new = await dedupe_client.set(key, "1", ex=dedupe_ttl, nx=True)
                    if is_new:
                        _log_dedupe_event(dedupe_logger, listing_id, "fresh", "first_seen")
                    else:
                        _log_dedupe_event(dedupe_logger, listing_id, "skipped", "duplicate_listing")
                        if not clean_output:
                            logger.info(f"Дубликат объявления {listing_id} — пропускаем уведомление")
                        result_meta["status"] = "skipped"
                        result_meta["reason"] = "duplicate_listing"
                        _log_validation_result(validation_logger, result_meta)
                        # Переходим к следующему сообщению без дальнейшей обработки
                        continue
                else:
                    _log_dedupe_event(dedupe_logger, None, "fresh", "missing_listing_id")

                # Извлекаем данные для поиска
                article = validated_result.get("query_article", "")
                ad_number = validated_result.get("listing_id", "")
                
                # Вызываем CacheSearchDaemon синхронно
                search_result = cache_search_run(
                    article=article,
                    ad_number=ad_number,
                    cache_result=cache_result,
                    debug=debug
                )
                result_meta["cache_found"] = bool(search_result.get("found"))
                result_meta["smart_code"] = search_result.get("smart_code")
                
                # Логируем результат поиска
                if search_result.get("found"):
                    brands = search_result.get('brands', [])
                    articles = search_result.get('articles', [])
                    logger.info(f"Артикул '{search_result.get('article')}' найден в кэше, smart: {search_result.get('smart_code')}, brands: {brands}, все артикулы записи: {articles}")
                    
                    # Вызываем ShablonFirst для валидации по 4-барьерному алгоритму
                    shablon_result = shablon_first_run(
                        data=validated_result,
                        brands=brands,
                        articles=articles,
                        brand_cache=brand_cache_result,
                        price_cache=price_view_cache_data,
                    )

                    # Сохраняем результат для последующего вывода
                    validated_result['shablon_validation'] = shablon_result
                    result_meta["matched_brand"] = shablon_result.get("matched_brand")
                    result_meta["matched_articles"] = shablon_result.get("matched_articles")
                    result_meta["reason"] = shablon_result.get("reason")
                    if shablon_result.get("status") == "passed":
                        result_meta["status"] = "passed"
                    else:
                        result_meta["status"] = "rejected"
                        if not result_meta.get("reason"):
                            result_meta["reason"] = "shablon_rejected"
                
                else:
                    logger.info(f"Артикул '{search_result.get('article')}' не найден в кэше")
                    result_meta["status"] = "rejected"
                    result_meta["reason"] = "article_not_found_in_cache"

            # Отправляем уведомление в Telegram для каждого обработанного сообщения (KISS)
            if validated_result:
                listing_data = validated_result.get('listing_data', {})
                result_meta.setdefault("listing_id", validated_result.get('listing_id'))
                result_meta.setdefault("title", listing_data.get('title'))
                notify_payload = {
                    # Что: ID/number
                    # Зачем: формировать ссылку
                    'listing_id': validated_result.get('listing_id'),
                    'number': listing_data.get('number'),
                    # Что: цены
                    'price_without_delivery': validated_result.get('price_without_delivery') or listing_data.get('price_without_delivery') or listing_data.get('price'),
                    'delivery_price': listing_data.get('delivery_price'),
                    # Что: бренд/артикул
                    'matched_brand': (validated_result.get('shablon_validation') or {}).get('matched_brand'),
                    'matched_articles': (validated_result.get('shablon_validation') or {}).get('matched_articles'),
                    'query_article': validated_result.get('query_article'),
                    'article': listing_data.get('query'),
                    # Что: текст
                    'title': listing_data.get('title'),
                    'listing_data': listing_data,
                }
                status_for_notify = result_meta.get("status")
                send_notification = False
                if notify_mode == 'off':
                    send_notification = False
                elif notify_mode == 'passed':
                    send_notification = status_for_notify == 'passed'
                else:  # all
                    send_notification = True

                if send_notification:
                    await telegram_notify(notify_payload)
                else:
                    if not clean_output:
                        logger.info(
                            "Пропускаю Telegram для %s: режим=%s, статус=%s",
                            result_meta.get("listing_id"),
                            notify_mode,
                            status_for_notify,
                        )

            # Выводим результат валидации и поиска
            if validated_result:
                if clean_output:
                    # Чистый вывод с цветами
                    if 'search_result' in locals() and search_result:
                        if search_result.get("found") and 'shablon_validation' in validated_result:
                            shablon = validated_result['shablon_validation']
                            listing_id = validated_result.get('listing_id', 'unknown')
                            article = validated_result.get('query_article', '')
                            
                            print(f"\n{BOLD}═══ Объявление #{message_count} [{listing_id}] ═══{RESET}")
                            print(f"Артикул: {article}")
                            print(f"Название: {validated_result.get('listing_data', {}).get('title', 'N/A')[:60]}...")
                            
                            if shablon['status'] == 'passed':
                                print(f"{GREEN}✅ ПРИНЯТО{RESET}")
                                print(f"  Бренд: {shablon.get('matched_brand')}")
                                print(f"  Артикулы: {shablon.get('matched_articles')}")
                            else:
                                print(f"{RED}❌ ОТКЛОНЕНО{RESET}")
                                print(f"  Причина: {RED}{shablon.get('reason')}{RESET}")
                        else:
                            # Не найдено в кэше
                            article = validated_result.get('query_article', '')
                            print(f"\n{YELLOW}⚠ Артикул '{article}' не найден в БД smart{RESET}")
                else:
                    # Стандартный вывод (как было)
                    print(f"[ВАЛИДНО #{message_count}]: {validated_result}")
                    # Если есть результат поиска - показываем его тоже
                    if 'search_result' in locals() and search_result:
                        if search_result.get("found"):
                            brands_str = ', '.join(search_result.get('brands', [])) if search_result.get('brands') else 'нет данных'
                            articles_str = ', '.join(search_result.get('articles', [])) if search_result.get('articles') else 'нет данных'
                            print(f"[НАЙДЕН в кэше]: Артикул '{article}' → Smart: {search_result.get('smart_code')}")
                            print(f"                 Бренды: {brands_str}")
                            print(f"                 Все артикулы записи: {articles_str}")
                            
                            # Выводим результат ShablonFirst валидации
                            if 'shablon_validation' in validated_result:
                                shablon = validated_result['shablon_validation']
                                if shablon['status'] == 'passed':
                                    print(f"[✅ SHABLON PASSED]: Бренд: {shablon.get('matched_brand')}, Артикулы: {shablon.get('matched_articles')}")
                                else:
                                    print(f"[❌ SHABLON REJECTED]: {shablon.get('reason')}")
                        else:
                            print(f"[НЕ НАЙДЕН в кэше]: Артикул '{article}'")
            else:
                print(f"[ОШИБКА #{message_count}]: validation failed")
                logger.warning(f"Message validation failed for message #{message_count}")
                result_meta.setdefault("status", "validation_failed")
                result_meta.setdefault("reason", "message_validator_returned_none")

            if result_meta.get("status") is None:
                result_meta["status"] = "rejected"
                result_meta.setdefault("reason", "unknown_reason")

            _log_validation_result(validation_logger, result_meta)
                
    except KeyboardInterrupt:
        logger.info("Получен сигнал завершения")
    finally:
        # Завершаем daemon task
        daemon_task.cancel()
        try:
            await dedupe_client.aclose()
        except Exception:
            pass
        logger.info("MainParent завершен")


def get_cache(db_host: str, db_port: int, db_name: str, db_user: str, db_password: str, debug: bool = False):
    """Получение кэша данных из БД для использования в других компонентах"""
    logger = get_logger(__name__)
    
    # Загружаем данные через child компонент
    cache_result = cache_loader_run(
        db_host=db_host,
        db_port=db_port, 
        db_name=db_name,
        db_user=db_user,
        db_password=db_password,
        debug_mode=debug
    )
    
    # Возвращаем готовые данные для использования
    return cache_result["data"]


def get_brand_cache(debug: bool = False):
    """Получение кэша данных брендов из локальной БД postgres для использования в других компонентах"""
    logger = get_logger(__name__)
    
    # Загружаем настройки из .env
    load_dotenv()
    brand_db_host = os.getenv('BRAND_DB_HOST', 'localhost')
    brand_db_port = int(os.getenv('BRAND_DB_PORT', '5432'))
    brand_db_name = os.getenv('BRAND_DB_NAME', 'postgres')
    brand_db_user = os.getenv('BRAND_DB_USER', 'postgres')
    brand_db_password = os.getenv('BRAND_DB_PASSWORD', 'root')
    
    # Загружаем данные брендов через child компонент
    brand_cache_result = brand_cache_loader_run(
        db_host=brand_db_host,
        db_port=brand_db_port,
        db_name=brand_db_name,
        db_user=brand_db_user,
        db_password=brand_db_password,
        debug_mode=debug
    )
    
    # Возвращаем готовые данные для использования
    return brand_cache_result["data"]


def _get_validation_logger(log_path: str) -> logging.Logger:
    """Создаёт или возвращает логгер для итоговых записей валидации."""
    logger = logging.getLogger("validation_results")
    if logger.handlers:
        return logger

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def _get_dedupe_logger(log_path: str) -> logging.Logger:
    """Логгер для фикса статуса объявлений на этапе дедупликации."""
    logger = logging.getLogger("dedupe_trace")
    if logger.handlers:
        return logger

    directory = os.path.dirname(log_path)
    if directory:
        os.makedirs(directory, exist_ok=True)

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def _build_initial_log_entry(message: dict) -> dict:
    """Подготавливает словарь с базовой информацией о сообщении."""
    if not message:
        return {"listing_id": None, "status": None, "reason": None}

    listing_id = next(iter(message.keys()), None)
    payload = message.get(listing_id, {}) if isinstance(message, dict) else {}
    title = None
    if isinstance(payload, dict):
        title = payload.get("title")
    return {
        "listing_id": listing_id,
        "status": None,
        "reason": None,
        "title": title,
    }


def _log_validation_result(logger: logging.Logger, meta: dict) -> None:
    """Пишет строку с результатом обработки (статус + причина)."""
    listing_id = meta.get("listing_id") or "unknown"
    status = meta.get("status") or "unknown"
    reason = meta.get("reason") or "no_reason"
    query_article = meta.get("query_article")
    brand_vals = meta.get("brand_field_values")
    article_vals = meta.get("article_field_values")
    matched_brand = meta.get("matched_brand")
    matched_articles = meta.get("matched_articles")
    smart_code = meta.get("smart_code")
    cache_found = meta.get("cache_found")

    parts = [
        f"listing={listing_id}",
        f"status={status}",
        f"reason={reason}",
    ]
    if query_article:
        parts.append(f"query_article={query_article}")
    if brand_vals:
        parts.append(f"brand_fields={brand_vals}")
    if article_vals:
        parts.append(f"article_fields={article_vals}")
    if matched_brand:
        parts.append(f"matched_brand={matched_brand}")
    if matched_articles:
        parts.append(f"matched_articles={matched_articles}")
    if smart_code:
        parts.append(f"smart={smart_code}")
    if cache_found is not None:
        parts.append(f"cache_found={cache_found}")

    logger.info(" | ".join(parts))


def _log_dedupe_event(logger: logging.Logger, listing_id: Optional[str], status: str, reason: str) -> None:
    """Пишет короткое событие по дедупликации в отдельный лог."""
    lid = listing_id or "unknown"
    status = status or "unknown"
    reason = reason or "no_reason"
    logger.info("listing=%s | status=%s | reason=%s", lid, status, reason)
