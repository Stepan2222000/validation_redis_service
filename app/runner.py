"""
Точка входа приложения для запуска Redis Stream обработки
"""

import asyncio
import os
from dotenv import load_dotenv
from logger import set_log_level  # Что: управление уровнем логов; Зачем: включать DEBUG по .env
from components.MainParent import run as main_parent_run

# Загружаем переменные окружения из .env
load_dotenv()


async def main():
    """Главная функция запуска приложения"""
    
    # Конфигурация Redis и БД из .env файла
    config = {
        'redis_host': os.getenv('REDIS_HOST', '127.0.0.1'),
        'redis_port': int(os.getenv('REDIS_PORT', '6379')),
        'redis_password': os.getenv('REDIS_PASSWORD') if os.getenv('REDIS_PASSWORD') else None,
        'stream_key': os.getenv('REDIS_STREAM_KEY', 'ebay_validation_stream'),
        'consumer_group': os.getenv('REDIS_CONSUMER_GROUP', 'parent_daemon_group'), 
        'consumer_name': os.getenv('REDIS_CONSUMER_NAME', 'validation_consumer_1'),
        'db_host': os.getenv('DB_HOST'),
        'db_port': int(os.getenv('DB_PORT', '5432')),
        'db_name': os.getenv('DB_NAME'),
        'db_user': os.getenv('DB_USER'),
        'db_password': os.getenv('DB_PASSWORD'),
        'debug': True  # Включаем отладочные логи
    }

    # Что: настраиваем уровень логов из .env (DEBUG=True)
    # Зачем: видеть подробные логи при отладке
    if os.getenv('DEBUG', 'False').lower() == 'true':
        set_log_level('DEBUG')
    
    print("🚀 Запуск обработчика Redis Stream...")
    print(f"📡 Подключение: {config['redis_host']}:{config['redis_port']}")
    print(f"📊 Stream: {config['stream_key']}")
    print(f"👥 Consumer Group: {config['consumer_group']}")
    print("⏹️  Для остановки нажмите Ctrl+C\n")
    
    try:
        # Запуск главного parent компонента
        await main_parent_run(**config)
        
    except KeyboardInterrupt:
        print("\n✋ Получен сигнал остановки")
    except Exception as e:
        print(f"❌ Ошибка: {e}")
    finally:
        print("🛑 Приложение завершено")


if __name__ == "__main__":
    # Запуск asyncio event loop
    asyncio.run(main())
