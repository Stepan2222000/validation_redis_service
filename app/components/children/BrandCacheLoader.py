"""
Description: Компонент для загрузки данных из PostgreSQL таблицы ebay_my_brand в память как Python словарь. 
Читает все записи из БД postgres.ebay_my_brand (id, connect_brands, brand_block) и возвращает готовую структуру данных. 
Выполняется синхронно при необходимости получения данных о брендах и блок-листах.

Role: children

Input:
- db_host: str (хост PostgreSQL сервера)
- db_port: int (порт PostgreSQL, по умолчанию 5432)
- db_name: str (имя базы данных, по умолчанию postgres)
- db_user: str (пользователь БД)
- db_password: str (пароль БД)
- debug_mode: bool (включить детальное логирование, по умолчанию False)

Output:
- data: List[Dict] (массив данных из БД, каждый элемент содержит: {id: str, connect_brands: List[str], brand_block: List[str]})
- total_records: int (общее количество загруженных записей из БД)
- loading_time_seconds: float (время выполнения загрузки в секундах)
- loaded_at: str (timestamp загрузки в формате ISO 8601)

Realization_parts:
1. Подключение к PostgreSQL БД postgres используя входные параметры
2. Выполнение SQL запроса для получения всех данных: SELECT id, connect_brands, brand_block FROM ebay_my_brand ORDER BY id
3. Обработка результатов запроса - преобразование PostgreSQL массивов в Python списки для полей connect_brands и brand_block
4. Формирование структуры данных с массивом data, где каждый элемент содержит: {id: str, connect_brands: List[str], brand_block: List[str]}
5. Добавление метаданных: loaded_at (текущий ISO timestamp), total_records (количество обработанных записей), loading_time_seconds
6. Логирование результатов операции и возврат готового словаря с данными и метаданными

Details:
- Синхронная обработка без async/await (простота KISS принцип)
- Без retry логики - fail fast принцип
- Детальное логирование в debug режиме
- Возвращает готовую структуру данных в памяти для валидации брендов
- Структура JSON: ключ (id) → валидные бренды (connect_brands) → запрещенные слова (brand_block)
"""

from typing import Dict, Any, List
import time
from datetime import datetime
import psycopg2
from logger import get_logger


def run(
    db_host: str,
    db_port: int = 5432,
    db_name: str = "postgres",
    db_user: str = "postgres", 
    db_password: str = "password",
    debug_mode: bool = False
) -> Dict[str, Any]:
    """Загрузка данных из PostgreSQL и возврат в виде dict"""
    logger = get_logger(__name__)
    start_time = time.time()
    
    logger.info("BrandCacheLoader: Начинаю загрузку данных из БД")
    
    # Логирование в debug режиме
    if debug_mode:
        logger.debug(f"BrandCacheLoader: Подключение к БД {db_name} на {db_host}:{db_port}")
    
    # Подключение к PostgreSQL
    connection = psycopg2.connect(
        host=db_host,
        port=db_port, 
        database=db_name,
        user=db_user,
        password=db_password
    )
    cursor = connection.cursor()
    
    if debug_mode:
        logger.debug("BrandCacheLoader: Успешное подключение к PostgreSQL")
    
    # SQL запрос для получения данных из таблицы ebay_my_brand
    query = "SELECT id, connect_brands, brand_block FROM ebay_my_brand ORDER BY id"
    
    if debug_mode:
        logger.debug(f"BrandCacheLoader: Выполняю SQL запрос: {query}")
    
    cursor.execute(query)
    rows = cursor.fetchall()
    
    if debug_mode:
        logger.debug(f"BrandCacheLoader: Получено {len(rows)} записей из БД")
    
    # Обработка результатов запроса
    data = []
    for row in rows:
        id_value, connect_brands, brand_block = row
        
        # Преобразование PostgreSQL массивов в Python списки
        connect_brands_list = list(connect_brands) if connect_brands else []
        brand_block_list = list(brand_block) if brand_block else []
        
        # Формирование структуры данных
        record = {
            "id": str(id_value),
            "connect_brands": connect_brands_list,
            "brand_block": brand_block_list
        }
        data.append(record)
    
    if debug_mode:
        logger.debug(f"BrandCacheLoader: Обработано {len(data)} записей")
    
    # Закрытие соединения с БД
    cursor.close()
    connection.close()
    
    # Вычисление времени выполнения
    end_time = time.time()
    loading_time_seconds = round(end_time - start_time, 3)
    
    # Получение текущего времени в ISO формате
    loaded_at = datetime.now().isoformat() + "Z"
    
    # Формирование финального результата
    result = {
        "data": data,
        "total_records": len(data),
        "loading_time_seconds": loading_time_seconds,
        "loaded_at": loaded_at
    }
    
    logger.info(f"BrandCacheLoader: Загружено {len(data)} записей за {loading_time_seconds}с")
    
    return result