"""
Description: Валидация объявлений eBay по 4-барьерному алгоритму защиты от неоригинальных запчастей

Role: children

Input:
- data: dict (данные объявления с артикулами и брендами)
- brands: list (бренды из БД smart)
- articles: list (артикулы из БД smart)
- brand_cache: dict (кэш брендов с connect_brands и block_list)
- price_cache: dict (кэш цен из Price_view с min_price)

Output:
- result: dict (статус валидации с деталями)

Realization_parts:
1. Предварительные проверки (condition, location)
2. Поиск основного бренда в кэше
3. Проверка блок-листа
4. Проверка бренда объявления
5. Проверка артикулов
6. Проверка цены по Price_view

Details:
- Нормализация: upper case + удаление всех символов кроме букв, цифр и пробелов
- При первом несовпадении - возвращаем rejected
- Логируем все этапы валидации
"""

import json
import logging
import re
import os
from typing import Dict, List, Optional, Any, Tuple
from dotenv import load_dotenv
from logger import get_logger

# Загружаем переменные окружения
load_dotenv()

# Инициализируем логгер
logger = get_logger(__name__)

TRACE_ENV_VAR = "SHABLON_TRACE"
TRACE_FILE_ENV_VAR = "SHABLON_TRACE_FILE"
TRACE_DEFAULT_PATH = "shablon_trace.log"
_TRACE_ON_VALUES = {"1", "true", "yes", "on"}
_trace_logger: Optional[logging.Logger] = None


def _is_trace_enabled() -> bool:
    """Возвращает True, если включено подробное логирование этапов."""
    return os.getenv(TRACE_ENV_VAR, "0").strip().lower() in _TRACE_ON_VALUES


def _get_trace_logger() -> logging.Logger:
    """Логгер для записи пошаговой трассы ShablonFirst."""
    global _trace_logger
    if _trace_logger is not None:
        return _trace_logger

    log_path = os.getenv(TRACE_FILE_ENV_VAR, TRACE_DEFAULT_PATH)
    if not os.path.isabs(log_path):
        log_path = os.path.join(os.getcwd(), log_path)

    log_dir = os.path.dirname(log_path)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    try:
        open(log_path, "a", encoding="utf-8").close()
    except OSError:
        pass

    trace_logger = logging.getLogger("shablon_trace")
    if not trace_logger.handlers:
        handler = logging.FileHandler(log_path, encoding="utf-8")
        trace_logger.addHandler(handler)
        trace_logger.setLevel(logging.INFO)
        trace_logger.propagate = False

    _trace_logger = trace_logger
    return trace_logger


def _ensure_trace_ready() -> None:
    """Гарантирует создание файла трассы при старте, если режим включен."""
    if _is_trace_enabled():
        try:
            _get_trace_logger()
        except Exception:
            # Не мешаем запуску сервиса, если подготовка логгера не удалась
            pass


_ensure_trace_ready()


def _trace(step: str, listing_id: str, result: str, details: Dict[str, Any]) -> None:
    """Пишет JSON-строку с результатом шага в отдельный файл."""
    try:
        payload = {
            "listing_id": listing_id,
            "step": step,
            "result": result,
            "details": details,
        }
        _get_trace_logger().info(json.dumps(payload, ensure_ascii=False))
    except Exception:
        # Не мешаем основной логике при ошибке записи трассы
        pass


def run(
    data: Dict[str, Any],
    brands: List[str],
    articles: List[str],
    brand_cache: Dict[str, Any],
    price_cache: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Главная функция валидации объявления по 4-барьерному алгоритму"""
    
    listing_id = data.get('listing_id', 'unknown')
    listing_data = data.get('listing_data', {})
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'
    trace_enabled = _is_trace_enabled()

    def trace(step: str, result: str, **details: Any) -> None:
        if trace_enabled:
            safe_details = {k: v for k, v in details.items() if v is not None}
            _trace(step, listing_id or 'unknown', result, safe_details)

    if not clean_output:
        logger.info(f"Начало валидации для listing_id: {listing_id}")
    trace(
        "start",
        "info",
        query_article=data.get('query_article'),
        brand_candidates=brands,
        article_candidates=articles,
        clean_output=clean_output,
    )
    
    # Результат по умолчанию
    result = {
        "status": "rejected",
        "reason": None,
        "matched_brand": None,
        "matched_articles": [],
        "original_message": data
    }
    
    # === ШАГ 0: Предварительные проверки ===
    
    # Проверка condition
    condition_ok, condition_info = _check_condition(listing_data)
    trace('condition', 'passed' if condition_ok else 'failed', **condition_info)
    if not condition_ok:
        reason = "Состояние товара не содержит 'New'"
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='condition')
        return result
    
    # Проверка location
    location_ok, location_info = _check_location(listing_data)
    trace('location', 'passed' if location_ok else 'failed', **location_info)
    if not location_ok:
        reason = "Товар находится в запрещенной локации"
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='location')
        return result
    
    if not clean_output:
        logger.debug("Предварительные проверки пройдены")

    # === ДОП: Глобальный блок-лист (из .env) применяем для всех брендов ===
    # Формат: GLOBAL_BLOCK_WORDS=word1,word2,word3
    global_block_str = os.getenv('GLOBAL_BLOCK_WORDS', '').strip()
    if global_block_str:
        global_block = [w.strip() for w in global_block_str.split(',') if w.strip()]
        if global_block:
            block_global, block_global_info = _check_blocklist(data, global_block, label='global')
            trace('global_blocklist', 'failed' if block_global else 'passed', **block_global_info)
            if block_global:
                if not clean_output:
                    logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {block_global}")
                result["reason"] = block_global
                trace('final', 'rejected', reason=block_global, stage='global_blocklist')
                return result
        else:
            trace('global_blocklist', 'skipped', configured=False, label='global')
    else:
        trace('global_blocklist', 'skipped', configured=False, label='global')

    # === ШАГ 1: Поиск основного бренда в кэше ===
    brand_config, brand_lookup_info = _find_brand_in_cache(brands, brand_cache)
    trace('brand_cache_lookup', 'passed' if brand_config else 'failed', **brand_lookup_info)
    
    if not brand_config:
        # Если бренд не найден - завершаем без ошибки (просто нет данных)
        reason = "Бренд из smart не найден в кэше брендов"
        if not clean_output:
            logger.info(f"Завершение обработки | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='brand_cache_lookup')
        return result
    
    # Извлекаем данные бренда
    brand_id = brand_config.get("id")
    connect_brands_raw = brand_config.get("connect_brands", [])
    brand_block = brand_config.get("brand_block", [])

    # ВАЖНО: Добавляем сам ID бренда в список разрешенных!
    connect_brands = [brand_id] + connect_brands_raw if brand_id else connect_brands_raw

    if not clean_output:
        logger.debug(f"Найден бренд: {brand_id}, "
                    f"connect_brands (с ID): {connect_brands}, "
                    f"brand_block: {brand_block}")

    # Сохраняем найденный бренд в результат
    result["matched_brand"] = brand_id
    
    # === ШАГ 2: Проверка блок-листа ===
    blocklist_result, blocklist_info = _check_blocklist(data, brand_block, label='brand')
    trace('brand_blocklist', 'failed' if blocklist_result else 'passed', **blocklist_info)

    if blocklist_result:
        # Найдено запрещенное слово
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {blocklist_result}")
        result["reason"] = blocklist_result
        trace('final', 'rejected', reason=blocklist_result, stage='brand_blocklist')
        return result
    
    if not clean_output:
        logger.debug("Блок-лист проверен успешно")
    
    # === ШАГ 3: Проверка бренда объявления ===
    brand_match_ok, brand_match_info = _check_brand_match(data, connect_brands)
    trace('brand_match', 'passed' if brand_match_ok else 'failed', **brand_match_info)

    if not brand_match_ok:
        reason = f"Бренд объявления не совпадает с разрешенными: {connect_brands}"
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='brand_match')
        return result
    
    if not clean_output:
        logger.debug("Бренд объявления проверен успешно")
    
    # === ШАГ 4: Проверка артикулов ===
    matched_articles, article_info = _check_articles(data, articles)
    trace('article_match', 'passed' if matched_articles else 'failed', **article_info)

    if not matched_articles:
        reason = f"Не найдено ни одного артикула из списка: {articles[:5]}..."  # Показываем первые 5
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='article_match')
        return result

    # === ШАГ 5: Проверка цены объявления ===
    price_with_delivery = data.get("price_with_delivery")  # Что: цена с доставкой; Зачем: проверка лимита
    smart_price_flag = os.getenv('USE_SMART_PRICE', '1').strip().lower()
    price_check_enabled = smart_price_flag not in {'0', 'false', 'no', 'off'}

    if price_check_enabled:
        price_ok, price_step, price_info = _check_price_threshold(
            price_with_delivery=price_with_delivery,
            matched_articles=matched_articles,
            price_cache=price_cache,
        )  # Что: сравниваем цену; Зачем: отсеять объявления с завышенной стоимостью
    else:
        price_ok = True
        price_step = 'skipped'
        price_info = {
            'reason': 'price_check_disabled',
            'flag_value': smart_price_flag,
        }
    trace('price_check', price_step, **price_info)

    if not price_ok:
        reason = price_info.get("reason", "price_validation_failed")
        if not clean_output:
            logger.error(f"ОТКЛОНЕНО | listing_id: {listing_id} | Причина: {reason}")
        result["reason"] = reason
        trace('final', 'rejected', reason=reason, stage='price_check')
        return result

    # Сохраняем найденные артикулы
    result["matched_articles"] = matched_articles
    if not clean_output:
        logger.debug(f"Артикулы проверены успешно. Найдено: {matched_articles}")
    
    # === ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ === 
    result["status"] = "passed"
    if not clean_output:
        logger.info(f"ПРИНЯТО | listing_id: {listing_id} | Бренд: {result['matched_brand']} | Артикулы: {matched_articles}")
    trace(
        'final',
        'passed',
        matched_brand=result.get('matched_brand'),
        matched_articles=matched_articles,
    )

    return result


def _normalize(text: str) -> str:
    """Нормализация строки в стиле GroupValidator: upper + удалить все не A–Z0–9."""
    if not text:
        return ""

    # Что: приводим к верхнему регистру
    # Зачем: регистронезависимое сравнение
    text = str(text).upper()

    # Что: удаляем все небуквенно-цифровые символы
    # Зачем: консистентность с GroupValidator ("SEA-DOO" -> "SEADOO")
    return re.sub(r"[^A-Z0-9]", "", text)


def _check_condition(listing_data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """Проверка condition: должно содержать 'new' в любом регистре"""
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'
    
    # Ищем поле condition регистронезависимо
    condition = None
    condition_key = None
    
    # Перебираем все ключи в словаре
    for key in listing_data:
        # Проверяем, является ли ключ вариацией слова "condition"
        if isinstance(key, str) and key.lower() == "condition":
            condition = listing_data[key]
            condition_key = key
            break

    info: Dict[str, Any] = {
        "field": condition_key,
        "value": condition,
    }
    
    # Если поле не найдено или пустое
    if condition is None or str(condition).strip() == "":
        if not clean_output:
            logger.debug("Поле condition отсутствует или пустое")
        info["reason"] = "missing_or_empty"
        info["contains_new"] = False
        return False, info
    
    contains_new = "new" in str(condition).lower()
    info["contains_new"] = contains_new
    
    if contains_new:
        if not clean_output:
            logger.debug(f"Condition '{condition}' (поле '{condition_key}') прошел проверку (содержит 'new')")
        return True, info
    
    if not clean_output:
        logger.debug(f"Condition '{condition}' (поле '{condition_key}') не прошел проверку (не содержит 'new')")
    info["reason"] = "keyword_new_missing"
    return False, info


def _check_location(listing_data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """Проверка location и страны производства: не должно быть заблокированных локаций."""
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'
    
    location = listing_data.get("location", "")  # Что: основная локация; Зачем: базовая проверка

    # Что: ищем поле Country/Region of Manufacture без учета регистра
    # Зачем: как в GroupValidator — дополнительная защита по стране производства
    country_region = ""
    for k, v in listing_data.items():
        if isinstance(k, str) and k.lower() == "country/region of manufacture":
            country_region = str(v or "")
            break

    info: Dict[str, Any] = {
        "location": location,
        "country_region": country_region,
        "matched_block": None,
        "configured": True,
        "blocked_locations": [],
    }

    if not location:
        # Если локация не указана - пропускаем
        if not clean_output:
            logger.debug("Поле location отсутствует, проверка пройдена")
        info["reason"] = "location_missing"
        info["configured"] = os.getenv("BLOCKED_LOCATIONS", "") != ""
        return True, info

    # Получаем список запрещенных локаций из .env
    blocked_locations_str = os.getenv("BLOCKED_LOCATIONS", "")
    if not blocked_locations_str:
        # Если блок-лист не настроен - пропускаем
        if not clean_output:
            logger.debug("BLOCKED_LOCATIONS не настроен, проверка пройдена")
        info["configured"] = False
        return True, info

    # Разбиваем строку на список локаций
    blocked_locations = [loc.strip() for loc in blocked_locations_str.split(",") if loc.strip()]
    info["blocked_locations"] = blocked_locations

    # Проверяем каждую запрещенную локацию (регистронезависимо)
    location_lower = str(location).lower()
    country_lower = country_region.lower()
    for blocked in blocked_locations:
        b = blocked.lower()
        if b in location_lower or (country_lower and b in country_lower):
            if not clean_output:
                src = "location" if b in location_lower else "Country/Region of Manufacture"
                logger.debug(
                    f"Location check: поле '{src}' содержит запрещенную локацию '{blocked}'"
                )
            info["matched_block"] = blocked
            info["source_field"] = "location" if b in location_lower else "country_region"
            return False, info

    if not clean_output:
        logger.debug(f"Location '{location}' прошла проверку")
    return True, info


def _find_brand_in_cache(brands: List[str], brand_cache: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Поиск основного бренда в кэше по брендам из smart"""
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'
    
    info: Dict[str, Any] = {
        "brands": brands,
        "cache_records": 0,
        "matched_brand": None,
        "source_brand": None,
    }

    if not brands:
        if not clean_output:
            logger.debug("Список brands из smart пустой")
        info["reason"] = "empty_brands"
        return None, info

    if not brand_cache or "data" not in brand_cache:
        if not clean_output:
            logger.debug("Кэш брендов пустой или неверного формата")
        info["reason"] = "empty_brand_cache"
        return None, info

    cache_data = brand_cache.get("data", [])
    info["cache_records"] = len(cache_data)

    # Перебираем все бренды из smart
    for brand in brands:
        normalized_brand = _normalize(brand)

        for cache_item in cache_data:
            cache_id = cache_item.get("id", "")
            normalized_cache_id = _normalize(cache_id)

            # 1. Сначала ищем совпадение с id в кэше
            if normalized_brand == normalized_cache_id:
                if not clean_output:
                    logger.debug(f"Найдено совпадение по ID: brand='{brand}' -> cache_id='{cache_id}'")
                info["matched_brand"] = cache_id
                info["source_brand"] = brand
                info["match_type"] = "id"
                return cache_item, info

            # 2. Затем ищем по connect_brands
            connect_brands_list = cache_item.get("connect_brands", [])
            for connect_brand in connect_brands_list:
                if normalized_brand == _normalize(connect_brand):
                    if not clean_output:
                        logger.debug(f"Найдено совпадение по connect_brands: brand='{brand}' -> cache_id='{cache_id}' (через '{connect_brand}')")
                    info["matched_brand"] = cache_id
                    info["source_brand"] = brand
                    info["match_type"] = "connect_brands"
                    info["matched_connect_brand"] = connect_brand
                    return cache_item, info

    if not clean_output:
        logger.debug("Основной бренд не найден в кэше")
    info["reason"] = "brand_not_found"
    return None, info


def _check_blocklist(
    data: Dict[str, Any],
    brand_block: List[str],
    label: str = 'brand',
) -> Tuple[Optional[str], Dict[str, Any]]:
    """Проверка блок-листа: сначала простой contains по upper(), затем нормализованный fallback."""
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'

    info: Dict[str, Any] = {
        "label": label,
        "terms": brand_block,
        "matched_word": None,
        "field": None,
        "mode": None,
        "checked_fields": 0,
    }

    if not brand_block:
        if not clean_output:
            logger.debug("Блок-лист пустой, проверка пройдена")
        info["reason"] = "blocklist_empty"
        return None, info

    # === Простой pass: только listing_data, contains по upper() ===
    listing_data = data.get("listing_data", {})
    for key, value in listing_data.items():
        if isinstance(value, str) and value:
            info["checked_fields"] += 1
            val_up = value.upper()  # Что: верхний регистр; Зачем: регистронезависимая проверка
            for blocked_word in brand_block:
                if blocked_word and blocked_word.upper() in val_up:
                    if not clean_output:
                        logger.debug(
                            f"Блок-лист(simple): найдено '{blocked_word}' в поле '{key}': '{value}'"
                        )
                    info.update({
                        "matched_word": blocked_word,
                        "field": key,
                        "mode": "simple",
                    })
                    return f"Найдено запрещенное слово '{blocked_word}' в поле '{key}'", info

    # === Fallback: нормализованный поиск по нескольким наборам полей ===
    fields_to_check = []

    # listing_data - все строковые поля
    for key, value in listing_data.items():
        if value and isinstance(value, str):
            fields_to_check.append((key, value))

    # article_field_values
    for value in data.get("article_field_values", []) or []:
        if value:
            fields_to_check.append(("article_field_values", value))

    # brand_field_values
    for value in data.get("brand_field_values", []) or []:
        if value:
            fields_to_check.append(("brand_field_values", value))

    for field_name, field_value in fields_to_check:
        info["checked_fields"] += 1
        normalized_value = _normalize(str(field_value))
        for blocked_word in brand_block:
            normalized_blocked = _normalize(blocked_word)
            if normalized_blocked and normalized_blocked in normalized_value:
                if not clean_output:
                    logger.debug(
                        f"Блок-лист(fallback): найдено '{blocked_word}' в '{field_name}': '{field_value}'"
                    )
                info.update({
                    "matched_word": blocked_word,
                    "field": field_name,
                    "mode": "normalized",
                })
                return f"Найдено запрещенное слово '{blocked_word}' в поле '{field_name}'", info

    if not clean_output:
        logger.debug("Блок-лист проверен, запрещенных слов не найдено")
    info["matched_word"] = None
    return None, info


def _check_brand_match(data: Dict[str, Any], connect_brands: List[str]) -> Tuple[bool, Dict[str, Any]]:
    """Проверка бренда объявления: ищет connect_brands в полях"""
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'

    info: Dict[str, Any] = {
        "connect_brands": connect_brands,
        "matched_brand": None,
        "source": None,
    }
    
    if not connect_brands:
        if not clean_output:
            logger.debug("Список connect_brands пустой")
        info["reason"] = "empty_connect_brands"
        return False, info
    
    # Сначала ищем в brand_field_values
    brand_values_raw = data.get("brand_field_values", [])
    info["brand_field_values"] = brand_values_raw
    brand_values = [v for v in brand_values_raw if v]
    
    if brand_values:  # Если есть непустые данные в brand_field_values
        for brand_value in brand_values:
            if brand_value:
                normalized_value = _normalize(str(brand_value))
                
                # Проверяем каждый бренд из connect_brands
                for connect_brand in connect_brands:
                    normalized_connect = _normalize(connect_brand)
                    
                    # Полное совпадение после нормализации
                    if normalized_connect and normalized_connect in normalized_value:
                        if not clean_output:
                            logger.debug(f"Найдено совпадение бренда в brand_field_values: '{brand_value}' == '{connect_brand}'")
                        info["matched_brand"] = connect_brand
                        info["source"] = "brand_field_values"
                        info["matched_value"] = brand_value
                        return True, info
        
        # Если brand_field_values есть, но совпадений нет
        if not clean_output:
            logger.debug(f"В brand_field_values не найдено совпадений с connect_brands: {connect_brands}")
        info["reason"] = "brand_fields_mismatch"
        return False, info
    
    # Если brand_field_values пустой - ищем в title
    listing_data = data.get("listing_data", {})
    title = listing_data.get("title", "")
    info["title"] = title
    
    if title:
        normalized_title = _normalize(title)
        
        # Ищем точное вхождение каждого бренда
        for connect_brand in connect_brands:
            normalized_connect = _normalize(connect_brand)
            
            # Проверяем точное вхождение (как отдельное слово или фраза)
            if normalized_connect in normalized_title:
                if not clean_output:
                    logger.debug(f"Найдено вхождение бренда в title: '{connect_brand}' в '{title}'")
                info["matched_brand"] = connect_brand
                info["source"] = "title"
                return True, info
    
    if not clean_output:
        logger.debug(f"В title не найдено вхождений connect_brands: {connect_brands}")
    info["reason"] = "not_matched"
    return False, info


def _check_articles(data: Dict[str, Any], articles: List[str]) -> Tuple[List[str], Dict[str, Any]]:
    """Проверка артикулов: ищет артикулы из smart в полях объявления"""
    
    # Проверяем режим clean_output
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'

    info: Dict[str, Any] = {
        "articles": articles,
        "matches": [],
        "article_field_values": data.get("article_field_values", []),
        "title_used": False,
    }
    
    if not articles:
        if not clean_output:
            logger.debug("Список articles из smart пустой")
        info["reason"] = "empty_articles"
        return [], info

    matched_articles: List[str] = []  # Список найденных артикулов

    # Сначала ищем в article_field_values
    article_values_raw = data.get("article_field_values", [])
    info["article_field_values"] = article_values_raw
    article_values = [v for v in article_values_raw if v]
    
    if article_values:  # Если есть непустые данные в article_field_values
        for article_value in article_values:
            if article_value:
                normalized_value = _normalize(str(article_value))
                
                # Проверяем каждый артикул из smart
                for article in articles:
                    normalized_article = _normalize(article)

                    # Что: сначала проверяем точное совпадение
                    # Зачем: приоритет точности
                    if normalized_value == normalized_article:
                        if not clean_output:
                            logger.debug(
                                f"Найдено точное совпадение артикула: '{article_value}' == '{article}'"
                            )
                        if article not in matched_articles:
                            matched_articles.append(article)
                        info["matches"].append({
                            "article": article,
                            "source": "article_field_values",
                            "value": article_value,
                            "match_type": "exact",
                        })
                        continue

                    # Что: затем допускаем подстрочное совпадение
                    # Зачем: соответствие логике GroupValidator в article-полях
                    if normalized_article and normalized_article in normalized_value:
                        if not clean_output:
                            logger.debug(
                                f"Найдено подстрочное совпадение артикула: '{article}' in '{article_value}'"
                            )
                        if article not in matched_articles:
                            matched_articles.append(article)
                        info["matches"].append({
                            "article": article,
                            "source": "article_field_values",
                            "value": article_value,
                            "match_type": "partial",
                        })
        
        # Если нашли хотя бы один артикул - возвращаем
        if matched_articles:
            if not clean_output:
                logger.info(f"Найдены артикулы в article_field_values: {matched_articles}")
            return matched_articles, info
        
        info["reason"] = "article_fields_mismatch"
        return [], info

    # Если article_field_values пустой или не найдено - ищем в title
    listing_data = data.get("listing_data", {})
    title = listing_data.get("title", "")
    
    if title:
        info["title_used"] = True
        normalized_title = _normalize(title)
        
        # Ищем каждый артикул
        for article in articles:
            normalized_article = _normalize(article)
            
            # Проверяем точное вхождение
            if normalized_article and normalized_article in normalized_title:
                if not clean_output:
                    logger.debug(f"Найдено вхождение артикула в title: '{article}' в '{title}'")
                if article not in matched_articles:
                    matched_articles.append(article)
                info["matches"].append({
                    "article": article,
                    "source": "title",
                    "match_type": "substring",
                })
    
    if matched_articles:
        if not clean_output:
            logger.info(f"Найдены артикулы: {matched_articles}")
    else:
        if not clean_output:
            logger.debug(f"Не найдено ни одного артикула из списка: {articles}")
        info["reason"] = "no_matches"
    
    return matched_articles, info


def _check_price_threshold(
    price_with_delivery: Any,
    matched_articles: List[str],
    price_cache: Dict[str, Dict[str, Any]],
) -> Tuple[bool, str, Dict[str, Any]]:
    """Проверяет, что цена с доставкой не превышает минимальную цену из Price_view."""
    clean_output = os.getenv('CLEAN_OUTPUT', 'False').lower() == 'true'

    info: Dict[str, Any] = {
        "matched_articles": matched_articles,
        "raw_price_with_delivery": price_with_delivery,
    }

    try:
        price_value = float(price_with_delivery)
    except (TypeError, ValueError):
        reason = "Цена с доставкой отсутствует или имеет неверный формат"
        info["reason"] = reason
        if not clean_output:
            logger.error(reason)
        return False, 'failed', info

    info["price_with_delivery"] = price_value

    # Что: проверяем положительное значение цены
    # Зачем: исключить объявления без валидной цены
    if price_value <= 0:
        reason = "Цена с доставкой отсутствует или равна 0"
        info["reason"] = reason
        if not clean_output:
            logger.error(reason)
        return False, 'failed', info

    for article in matched_articles:
        smart_code, price_record = _find_price_entry(article, price_cache)  # Что: ищем запись; Зачем: получить лимит цены
        if not price_record:
            continue

        min_price = price_record.get("min_price")
        info.update({
            "checked_article": article,
            "smart_code": smart_code,
            "min_price": min_price,
        })

        if min_price is None:
            # ВАЖНО: Если минимальной цены нет - пропускаем проверку цены (не отклоняем объявление)
            reason = f"Минимальная цена не указана для артикула {article} (smart {smart_code}) - пропускаем проверку цены"
            info["reason"] = "min_price_missing_skipped"
            if not clean_output:
                logger.warning(reason)
            # Возвращаем успех - объявление проходит валидацию
            return True, 'passed', info

        try:
            min_price_value = float(min_price)
        except (TypeError, ValueError):
            reason = f"Неверный формат минимальной цены: {min_price}"
            info["reason"] = reason
            if not clean_output:
                logger.error(reason)
            return False, 'failed', info

        info["min_price"] = min_price_value
        if smart_code is not None:
            info["smart_code"] = str(smart_code)

        if price_value < min_price_value:
            if not clean_output:
                logger.debug(
                    "Цена %s прошла проверку (порог %s, smart %s)",
                    price_value,
                    min_price_value,
                    smart_code,
                )
            info["min_price"] = min_price_value
            return True, 'passed', info

        reason = (
            f"Цена {price_value} превышает допустимую {min_price_value} для smart {smart_code}"
        )
        info["reason"] = reason
        if not clean_output:
            logger.error(reason)
        return False, 'failed', info

    # ВАЖНО: Если цена не найдена в Price_view - пропускаем проверку цены (не отклоняем)
    reason = "Цена не найдена в Price_view для найденных артикулов - пропускаем проверку цены"
    info["reason"] = "price_not_in_view_skipped"
    if not clean_output:
        logger.warning(reason)
    # Возвращаем успех - объявление проходит валидацию
    return True, 'passed', info


def _find_price_entry(
    article: str,
    price_cache: Dict[str, Dict[str, Any]],
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Ищет запись Price_view по артикулу с учетом нормализации."""
    normalized_target = _normalize(article)

    if isinstance(price_cache, dict):
        items = price_cache.items()
    else:
        # Что: fallback для непредвиденных структур
        # Зачем: сохранить корректность при отличной структуре данных
        items = enumerate(price_cache)  # type: ignore[arg-type]

    for smart_code, record in items:
        if not isinstance(record, dict):
            continue

        for candidate in _extract_article_candidates(record):
            if _normalize(candidate) == normalized_target:
                return str(smart_code), record

    return None, None


def _extract_article_candidates(record: Dict[str, Any]) -> List[str]:
    """Возвращает все строковые значения артикулов из записи Price_view."""
    candidates: List[str] = []

    for key, value in record.items():
        key_lower = str(key).lower()
        if 'article' not in key_lower and 'артик' not in key_lower:
            continue

        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, (list, tuple)):
            # Что: добавляем строковые значения из коллекций
            # Зачем: учесть массивы артикулов из БД
            candidates.extend(str(item) for item in value if isinstance(item, str))

    return candidates
