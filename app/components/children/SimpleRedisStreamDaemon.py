"""
Description: Daemon для постоянного чтения сообщений из Redis Stream и передачи в parent компонент

Role: children

Input:
- redis_host: str (хост Redis сервера)
- redis_port: int (порт Redis сервера)
- redis_password: str (пароль, может быть None)
- stream_key: str (ключ Redis Stream для чтения)
- consumer_group: str (имя consumer group)
- consumer_name: str (имя consumer)
- output_queue: Any (asyncio.Queue для передачи сообщений)
- debug: bool (включить отладочные логи)

Output:
- None (daemon работает бесконечно, передает данные через output_queue)

Realization_parts:
1. Подключение к Redis через redis.asyncio
2. Бесконечный цикл чтения сообщений из stream
3. Парсинг сообщений из байтов в строки
4. Передача данных в output_queue
5. ACK сообщений после передачи
6. Простая обработка ошибок с переподключением

Details:
- Использует xreadgroup для чтения в рамках consumer group
- Автоматически переподключается при ошибках
- Передает только данные сообщений (без метаданных)
"""

import asyncio
import json
import os
from typing import Optional, Any
import redis.asyncio as redis
from redis.exceptions import ResponseError
from logger import get_logger


async def run(redis_host: str, redis_port: int, redis_password: Optional[str], 
              stream_key: str, consumer_group: str, consumer_name: str,
              output_queue: Any, debug: bool = False) -> None:
    """Daemon для чтения Redis Stream и передачи в parent компонент"""
    logger = get_logger(__name__)
    
    if debug:
        logger.info(f"Запуск daemon: {redis_host}:{redis_port}, stream={stream_key}")
    
    client = None
    
    # Основной daemon цикл
    while True:
        try:
            # Подключение к Redis при необходимости
            if client is None:
                client = await _connect_to_redis(redis_host, redis_port, redis_password, debug)
                await _ensure_consumer_group(client, stream_key, consumer_group, debug)
            
            # Готовим параметры чтения из .env (переопределяем дефолты)
            batch_size = int(os.getenv('REDIS_BATCH_SIZE', '10'))  # Что: размер пачки; Зачем: контроль нагрузки
            block_ms = int(os.getenv('REDIS_BLOCK_MS', '5000'))    # Что: блокировка; Зачем: снизить CPU idle

            # Чтение сообщений из stream
            messages = await client.xreadgroup(
                groupname=consumer_group,
                consumername=consumer_name,
                streams={stream_key: '>'},  # '>' = только новые сообщения для группы
                count=batch_size,           # Читаем batch_size сообщений за раз
                block=block_ms              # Блокируем на block_ms мс если нет сообщений
            )
            
            # Обработка полученных сообщений
            for stream_name, stream_messages in messages:
                for message_id, message_data in stream_messages:
                    await _process_single_message(
                        client, message_id, message_data, output_queue,
                        stream_key, consumer_group, debug
                    )
                        
        except Exception as e:
            logger.error(f"Ошибка daemon: {e}")
            
            # Закрытие соединения при ошибке
            if client:
                try:
                    await client.aclose()
                except:
                    pass
                client = None
            
            # Пауза перед повторной попыткой
            await asyncio.sleep(1)


async def _connect_to_redis(redis_host: str, redis_port: int, 
                           redis_password: Optional[str], debug: bool = False):
    """Подключение к Redis с проверкой соединения"""
    logger = get_logger(__name__)
    
    if debug:
        logger.info("Подключение к Redis...")
    
    client = redis.Redis(
        host=redis_host,
        port=redis_port, 
        password=redis_password,
        decode_responses=False  # Получаем байты для корректного парсинга
    )
    
    await client.ping()  # Проверка соединения
    
    if debug:
        logger.info("Подключен к Redis")
    
    return client


async def _ensure_consumer_group(client, stream_key: str, consumer_group: str, debug: bool = False) -> None:
    """Гарантирует наличие consumer group; создаёт, если нет."""
    logger = get_logger(__name__)
    try:
        # Что: создаём группу с ID '$' (начать с новых сообщений) и MKSTREAM
        # Зачем: не падать на первом запуске, если группа не создана
        await client.xgroup_create(name=stream_key, groupname=consumer_group, id='$', mkstream=True)
        if debug:
            logger.info(f"Создана consumer group '{consumer_group}' для stream '{stream_key}'")
    except ResponseError as e:
        # Если группа уже существует — игнорируем
        if 'BUSYGROUP' in str(e):
            if debug:
                logger.info(f"Consumer group '{consumer_group}' уже существует")
        else:
            raise


def _parse_message_data(message_data: dict) -> dict:
    """Парсинг байтов сообщения в строки и распаковка JSON из поля 'data'"""
    
    # Декодируем байты в строки
    parsed_data = {}
    for key, value in message_data.items():
        str_key = key.decode('utf-8') if isinstance(key, bytes) else str(key)
        str_value = value.decode('utf-8') if isinstance(value, bytes) else str(value)
        parsed_data[str_key] = str_value
    
    # Если есть поле 'data' с JSON - распаковываем его
    if 'data' in parsed_data:
        try:
            json_data = json.loads(parsed_data['data'])
            return json_data  # Возвращаем содержимое JSON, а не обертку
        except (json.JSONDecodeError, TypeError):
            # Если не удалось распарсить JSON - возвращаем как есть
            pass
    
    return parsed_data


async def _process_single_message(client, message_id, message_data, output_queue, 
                                 stream_key: str, consumer_group: str, debug: bool = False):
    """Обработка одного сообщения: парсинг, отправка в очередь, ACK"""
    logger = get_logger(__name__)
    
    if debug:
        logger.info(f"Получено сообщение: {message_id}")
    
    # Парсинг байтов в строки  
    parsed_data = _parse_message_data(message_data)
    
    # Передача в parent через очередь
    await output_queue.put(parsed_data)
    
    # Подтверждение обработки
    await client.xack(stream_key, consumer_group, message_id)
    
    if debug:
        logger.info(f"ACK: {message_id}")
