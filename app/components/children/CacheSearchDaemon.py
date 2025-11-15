"""
Description: Поиск артикула в загруженном кеше БД с нормализацией

Role: children

Input:
- article: str (артикул для поиска)
- ad_number: str (номер объявления для логирования)
- cache_result: dict (результат от DatabaseCacheLoader)
- debug: bool (режим отладки)

Output:
- dict: {"found": bool, "article": str, "smart_code": str, "brands": list, "articles": list}

Realization_parts:
1. Нормализация входящего артикула (верхний регистр, удаление лишних символов)
2. Поиск по точному совпадению в cache_result["data"]
3. Возврат результата с найденным smart_code или пустого результата

Details:
- Использует нормализацию: upper() + regex удаление всех символов кроме букв, цифр и пробелов
- Поиск только по точному совпадению нормализованных значений
- Возвращает первый найденный smart_code при совпадении
"""

from typing import Dict, Any
import re
from logger import get_logger


def run(article: str, ad_number: str, cache_result: Dict[str, Any], debug: bool = False) -> Dict[str, Any]:
    """Поиск артикула в кеше БД"""
    logger = get_logger(__name__)
    
    if debug:
        logger.info(f"CacheSearchDaemon: начинаю поиск артикула '{article}' для объявления {ad_number}")
    
    # Что: извлекаем данные из результата кеш-лоадера
    # Зачем: получить список записей для поиска
    cache_data = cache_result.get("data", [])
    
    # Что: нормализуем входящий артикул
    # Зачем: для единообразного сравнения
    normalized_article = _normalize_article(article)
    
    # Что: вызываем поиск в кеше
    # Зачем: найти точное совпадение артикула
    search_result = _search_in_cache(normalized_article, cache_data, debug)
    
    # Что: добавляем оригинальный артикул в результат
    # Зачем: для отладки и логирования в parent компоненте
    search_result["article"] = article
    
    return search_result


def _normalize_article(article: str) -> str:
    """Нормализация артикула: верхний регистр и удаление лишних символов"""
    # Что: приводим к верхнему регистру
    normalized = article.upper()
    
    # Что: удаляем все кроме букв (A-Z), цифр (0-9) и пробелов
    # Зачем: для единообразного сравнения артикулов
    # Примеры: "BRP-Marine/123" -> "BRP MARINE123", "abc-def_456" -> "ABC DEF456"
    normalized = re.sub(r'[^A-Z0-9\s]', '', normalized)
    
    return normalized


def _search_in_cache(normalized_article: str, cache_data: list, debug: bool = False) -> Dict[str, Any]:
    """Поиск нормализованного артикула в данных кеша"""
    logger = get_logger(__name__)
    
    if debug:
        logger.info(f"Ищу нормализованный артикул '{normalized_article}' в кеше из {len(cache_data)} записей")
    
    # Что: проходим по каждой записи в кеше
    # Зачем: нужно найти запись с нужным артикулом
    for record in cache_data:
        # Что: получаем список артикулов для этой записи
        articles_list = record.get("articles", [])
        
        # Что: проверяем каждый артикул из списка
        for cache_article in articles_list:
            # Что: нормализуем артикул из кеша
            # Зачем: для точного сравнения с входным артикулом
            normalized_cache_article = _normalize_article(cache_article)
            
            # Что: сравниваем нормализованные артикулы
            if normalized_cache_article == normalized_article:
                # Что: возвращаем результат с найденным smart_code
                smart_code = record.get("smart", "")
                brands = record.get("brands", [])
                articles = record.get("articles", [])  # Все артикулы из этой записи
                if debug:
                    logger.info(f"Найден артикул '{normalized_article}' -> smart_code: {smart_code}, brands: {brands}, articles: {articles}")
                return {
                    "found": True,
                    "smart_code": smart_code,
                    "brands": brands,
                    "articles": articles  # Возвращаем все артикулы из записи
                }
    
    # Что: если ничего не нашли - возвращаем отрицательный результат
    if debug:
        logger.info(f"Артикул '{normalized_article}' не найден в кеше")
    return {"found": False, "brands": [], "articles": []}