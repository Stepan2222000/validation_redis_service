"""
Description: Компонент для загрузки данных из PostgreSQL таблицы smart в память как Python словарь. 
Читает все записи из БД parts_info.smart (smart, бренд, артикул) и возвращает готовую структуру данных. 
Выполняется синхронно при необходимости получения данных.

Role: children

Input:
- db_host: str (хост PostgreSQL сервера)
- db_port: int (порт PostgreSQL, по умолчанию 5432)
- db_name: str (имя базы данных parts_info)
- db_user: str (пользователь БД)
- db_password: str (пароль БД)
- debug_mode: bool (включить детальное логирование, по умолчанию False)

Output:
- data: List[Dict] (массив данных из БД, каждый элемент содержит: {smart: str, brands: List[str], articles: List[str]})
- total_records: int (общее количество загруженных записей из БД)
- loading_time_seconds: float (время выполнения загрузки в секундах)
- loaded_at: str (timestamp загрузки в формате ISO 8601)

Realization_parts:
1. Подключение к PostgreSQL БД parts_info используя входные параметры
2. Выполнение SQL запроса для получения всех данных: SELECT smart, бренд, артикул FROM smart ORDER BY smart
3. Обработка результатов запроса - преобразование PostgreSQL массивов в Python списки для полей бренд и артикул
4. Формирование структуры данных с массивом data, где каждый элемент содержит: {smart: str, brands: List[str], articles: List[str]}
5. Добавление метаданных: loaded_at (текущий ISO timestamp), total_records (количество обработанных записей), loading_time_seconds
6. Логирование результатов операции и возврат готового словаря с данными и метаданными

Details:
- Синхронная обработка без async/await (простота KISS принцип)
- Без retry логики - fail fast принцип
- Детальное логирование в debug режиме
- Возвращает готовую структуру данных в памяти
"""

from typing import Dict, Any, List
import time
from datetime import datetime
import psycopg2
from logger import get_logger


def run(
    db_host: str,
    db_port: int = 5432,
    db_name: str = "parts_info",
    db_user: str = "username", 
    db_password: str = "password",
    debug_mode: bool = False
) -> Dict[str, Any]:
    """Загрузка данных из PostgreSQL и возврат в виде dict"""
    logger = get_logger(__name__)
    start_time = time.time()
    
    logger.info("DatabaseCacheLoader: Начинаю загрузку данных из БД")
    
    # Логирование в debug режиме
    if debug_mode:
        logger.debug(f"DatabaseCacheLoader: Подключение к БД {db_name} на {db_host}:{db_port}")
    
    # Подключение к PostgreSQL (простое подключение - KISS принцип)
    db_conn = psycopg2.connect(
        host=db_host,
        port=db_port,
        database=db_name,
        user=db_user,
        password=db_password
    )
    
    try:
        # Выполнение SQL запроса для получения всех записей
        with db_conn.cursor() as cursor:
            sql_query = "SELECT smart, бренд, артикул FROM smart ORDER BY smart"
            if debug_mode:
                logger.debug(f"DatabaseCacheLoader: Выполняю запрос: {sql_query}")
            
            cursor.execute(sql_query)
            db_records = cursor.fetchall()  # Получаем все записи сразу (KISS принцип)
            
            if debug_mode:
                logger.debug(f"DatabaseCacheLoader: Получено {len(db_records)} записей из БД")
        
    finally:
        # Гарантированное закрытие соединения с БД
        db_conn.close()
        if debug_mode:
            logger.debug("DatabaseCacheLoader: Соединение с БД закрыто")
    
    # Обработка результатов - формирование JSON структуры (простая последовательная обработка)
    cache_data = []
    for record in db_records:
        smart_id = record[0]      # Поле smart - строка
        brands_array = record[1]  # PostgreSQL массив брендов
        articles_array = record[2] # PostgreSQL массив артикулов
        
        # Преобразуем PostgreSQL массивы в Python списки (простое преобразование)
        brands_list = list(brands_array) if brands_array else []
        articles_list = list(articles_array) if articles_array else []
        
        cache_data.append({
            "smart": smart_id,
            "brands": brands_list,
            "articles": articles_list
        })
    
    # Добавляем метаданные к JSON (без лишней сложности)
    loaded_timestamp = datetime.now().isoformat() + "Z"
    cache_json = {
        "data": cache_data,
        "loaded_at": loaded_timestamp,
        "total_records": len(cache_data)
    }
    
    logger.info(f"DatabaseCacheLoader: Загружено {len(cache_data)} записей из таблицы smart")
    
    # Подсчитываем метрики для результата
    execution_time = time.time() - start_time  # Время выполнения
    
    logger.info(f"DatabaseCacheLoader: Данные готовы к использованию ({len(cache_data)} записей)")
    
    # Добавляем время выполнения к метаданным
    cache_json["loading_time_seconds"] = round(execution_time, 2)
    
    # Возвращаем готовый dict с данными и метаданными  
    return cache_json