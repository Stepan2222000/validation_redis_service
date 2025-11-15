"""
Description: Компонент загружает прайс-данные из представления v_smart_min_prices и
объединяет их с переданным smart-кэшем (артикулы и бренды) для последующей валидации.

Role: children

Input:
- db_host: str (хост PostgreSQL сервера с витриной цен)
- db_port: int (порт PostgreSQL сервера)
- db_name: str (имя базы данных)
- db_user: str (пользователь базы данных)
- db_password: str (пароль пользователя базы данных)
- smart_cache: Optional[List[Dict[str, Any]]] (результат DatabaseCacheLoader, содержит smart → артикулы/бренды)
- debug_mode: bool (включить детальное логирование)

Output:
- data: Dict[str, Dict[str, Any]] (ключ — smart, значение — объединённая запись с артикулами и ценами)
- total_records: int (количество записей в итоговом кэше)
- loading_time_seconds: float (время подготовки кэша в секундах)
- loaded_at: str (штамп времени загрузки в ISO 8601)

Realization_parts:
1. Подключение к PostgreSQL и чтение представления public.v_smart_min_prices
2. Преобразование результата в промежуточный словарь `smart → прайс-данные`
3. Сшивка прайс-данных с переданным smart-кэшем без повторного запроса в parts_admin
4. Формирование итогового кэша и метаданных

Details:
- Выполняется синхронно, вызывается один раз при старте parent-компонента
- Требует, чтобы smart_cache был подготовлен заранее (через DatabaseCacheLoader)
"""

from datetime import datetime
import time
from typing import Any, Dict, List, Optional

import psycopg2

from logger import get_logger


def run(
    db_host: str,
    db_port: int,
    db_name: str,
    db_user: str,
    db_password: str,
    smart_cache: Optional[List[Dict[str, Any]]] = None,
    debug_mode: bool = False,
) -> Dict[str, Any]:
    """Возвращает объединённый кэш smart → прайс-данные."""
    logger = get_logger(__name__)

    start_time = time.time()

    if debug_mode:
        logger.debug(
            "PriceViewCacheLoader: подключение к %s:%s/%s",
            db_host,
            db_port,
            db_name,
        )

    connection = psycopg2.connect(
        host=db_host,
        port=db_port,
        database=db_name,
        user=db_user,
        password=db_password,
    )

    try:
        with connection.cursor() as cursor:
            sql_query = (
                "SELECT smart, min_price_ebay, seller_name, item_number, "
                "min_price_market, min_price_market_name, min_price_overall, min_price_source "
                "FROM public.v_smart_min_prices"
            )
            if debug_mode:
                logger.debug("PriceViewCacheLoader: SQL -> %s", sql_query)

            cursor.execute(sql_query)
            rows = cursor.fetchall()
            columns = [col.name if hasattr(col, "name") else col[0] for col in cursor.description]
    finally:
        connection.close()

    price_cache: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        row_dict = {columns[index]: value for index, value in enumerate(row)}
        smart_value = str(row_dict.pop("smart", "")).strip()
        if not smart_value:
            continue

        price_record: Dict[str, Any] = {}
        for field_name, field_value in row_dict.items():
            if isinstance(field_value, tuple):
                price_record[field_name] = list(field_value)
            else:
                price_record[field_name] = field_value

        price_record["min_price"] = price_record.get("min_price_overall")
        price_cache[smart_value] = price_record

    merged_cache: Dict[str, Dict[str, Any]] = {}
    smart_cache_map: Dict[str, Dict[str, Any]] = {}

    if smart_cache:
        for entry in smart_cache:
            smart_key = str(entry.get("smart", "")).strip()
            if not smart_key:
                continue
            smart_cache_map[smart_key] = entry

    for smart_key, entry in smart_cache_map.items():
        merged_record: Dict[str, Any] = {
            "articles": list(entry.get("articles", []) or []),
            "brands": list(entry.get("brands", []) or []),
        }
        price_record = price_cache.get(smart_key)
        if price_record:
            merged_record.update(price_record)
        else:
            merged_record["min_price"] = None
        merged_cache[smart_key] = merged_record

    for smart_key, price_record in price_cache.items():
        if smart_key in merged_cache:
            continue
        merged_cache[smart_key] = {
            "articles": [],
            "brands": [],
            **price_record,
        }

    total_records = len(merged_cache)
    loading_time_seconds = round(time.time() - start_time, 3)
    loaded_at = datetime.now().isoformat() + "Z"

    matched_count = sum(1 for smart_key in price_cache if smart_key in merged_cache)
    if debug_mode:
        logger.debug(
            "PriceViewCacheLoader: строк в витрине=%s, совпадений со smart=%s",
            len(price_cache),
            matched_count,
        )

    logger.info(
        "PriceViewCacheLoader: подготовлен кэш из %s записей за %ss",
        total_records,
        loading_time_seconds,
    )

    return {
        "data": merged_cache,
        "total_records": total_records,
        "loading_time_seconds": loading_time_seconds,
        "loaded_at": loaded_at,
    }
