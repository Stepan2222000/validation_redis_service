"""
Description: Компонент для разбора и валидации структуры сообщений из Redis Stream.
Извлекает номер объявления, артикул из query, данные объявления, собирает артикулы и бренды.
Проверяет обязательные поля и подготавливает структурированные данные для обработки.

Role: children

Input:
- message: Dict[str, Any] (сообщение из Redis в формате {"номер объявления": {поля_объявления}})
- required_fields: List[str] (список обязательных полей)
- article_fields: List[str] (список полей с артикулами)
- brand_fields: List[str] (список полей с брендами)

Output:
- query_article: str (артикул из ключа "query")
- listing_id: str (ID объявления)
- listing_data: Dict[str, Any] (все данные объявления)
- price_with_delivery: float (цена с доставкой из "price")
- price_without_delivery: float (цена без доставки из "price_without_delivery")
- article_field_values: List[str] (значения из полей артикулов, только непустые)
- brand_field_values: List[str] (значения из полей брендов, только непустые)

Realization_parts:
1. Проверка структуры сообщения (один ключ-объявление)
2. Извлечение listing_id и данных объявления
3. Извлечение и проверка артикула из поля "query"
4. Очистка и преобразование цен в float
5. Сбор значений из полей артикулов (регистронезависимо)
6. Сбор значений из полей брендов (регистронезависимо)
7. Проверка наличия обязательных полей с логированием
8. Возврат структурированного результата
"""

from typing import Dict, List, Any, Optional
import re
from logger import get_logger


def clean_price(value: Any) -> float:
    """Очищает значение от символов и преобразует в float"""
    if value is None:
        return 0.0
    
    # Преобразуем в строку
    str_value = str(value)
    
    # Убираем все кроме цифр и точки
    cleaned = re.sub(r'[^0-9.]', '', str_value)
    
    # Если пустая строка после очистки
    if not cleaned:
        return 0.0
    
    # Пытаемся преобразовать в float
    try:
        return float(cleaned)
    except (ValueError, TypeError):
        return 0.0


def collect_field_values(data: Dict[str, Any], field_names: List[str]) -> List[str]:
    """Собирает значения из указанных полей (регистронезависимо). Возвращает только непустые значения"""
    values = []
    
    # Создаем словарь с lowercase ключами для быстрого поиска
    data_lower = {k.lower(): v for k, v in data.items()}
    
    for field_name in field_names:
        field_lower = field_name.lower()
        
        # Ищем поле регистронезависимо
        if field_lower in data_lower:
            value = data_lower[field_lower]
            
            # Добавляем только непустые значения (не None и не пустая строка)
            if value is not None and value != "":
                values.append(str(value))
    
    return values


def _normalize_field_values(values: List[str]) -> List[str]:
    """Нормализует список значений: верхний регистр + удаление спецсимволов"""
    # Что: обрабатываем каждое значение из списка
    # Зачем: нормализация для унификации данных
    normalized = []
    
    for value in values:
        # Что: удаляем все символы кроме букв, цифр и пробелов, переводим в верхний регистр
        # Зачем: унификация формата данных
        clean_value = re.sub(r'[^a-zA-Z0-9\s]', '', value).upper()
        
        # Что: проверяем что результат не пустой
        # Зачем: исключаем пустые значения из результата
        if clean_value.strip():
            normalized.append(clean_value)
    
    return normalized


def run(message: Dict[str, Any], 
        required_fields: List[str], 
        article_fields: List[str], 
        brand_fields: List[str]) -> Optional[Dict[str, Any]]:
    """Основная функция валидации сообщения"""
    logger = get_logger(__name__)
    
    # Проверка что сообщение не пустое
    if not message:
        logger.error("Message cannot be None or empty")
        return None
    
    # Проверка что в сообщении ровно одно объявление
    if len(message) != 1:
        logger.error(f"Message must contain exactly one listing, got {len(message)}")
        return None
    
    # Извлекаем listing_id (ключ верхнего уровня)
    listing_id = list(message.keys())[0]
    logger.debug(f"Обработка объявления: {listing_id}")
    
    # Извлекаем данные объявления
    listing_data = message[listing_id]
    
    # Проверяем что это словарь
    if not isinstance(listing_data, dict):
        logger.error(f"Listing data must be a dictionary, got {type(listing_data)}")
        return None
    
    # Извлекаем артикул из поля "query"
    query_article = listing_data.get('query', '')
    if not query_article:
        logger.error('Query article cannot be empty')
        return None
    
    # Извлекаем и очищаем цены
    price_with_delivery = clean_price(listing_data.get('price'))
    price_without_delivery = clean_price(listing_data.get('price_without_delivery'))
    
    # Собираем значения из полей артикулов
    article_field_values = collect_field_values(listing_data, article_fields)
    
    # Собираем значения из полей брендов
    brand_field_values = collect_field_values(listing_data, brand_fields)
    
    # Проверяем наличие обязательных полей
    for required_field in required_fields:
        # Проверяем регистронезависимо
        field_found = any(
            k.lower() == required_field.lower() 
            for k in listing_data.keys()
        )
        
        if not field_found:
            logger.warning(
                f"Required field '{required_field}' not found in listing {listing_id}"
            )
    
    # Что: нормализуем списки артикулов и брендов перед возвратом
    # Зачем: унификация данных согласно бизнес-требованиям
    normalized_article_values = _normalize_field_values(article_field_values)
    normalized_brand_values = _normalize_field_values(brand_field_values)
    
    # Возвращаем структурированный результат
    return {
        "query_article": query_article,
        "listing_id": listing_id,
        "price_with_delivery": price_with_delivery,
        "price_without_delivery": price_without_delivery,
        "article_field_values": normalized_article_values,
        "brand_field_values": normalized_brand_values,
        "listing_data": listing_data
        
    }
