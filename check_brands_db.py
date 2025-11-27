#!/usr/bin/env python3
"""
Скрипт для просмотра валидных брендов из БД ebay_admin.ebay_my_brand
"""

import psycopg2
from dotenv import load_dotenv
import os

load_dotenv()

# Параметры подключения из .env
db_config = {
    "host": os.getenv("BRAND_DB_HOST", "81.30.105.134"),
    "port": int(os.getenv("BRAND_DB_PORT", 5405)),
    "database": os.getenv("BRAND_DB_NAME", "ebay_admin"),
    "user": os.getenv("BRAND_DB_USER", "admin"),
    "password": os.getenv("BRAND_DB_PASSWORD", "Password123")
}

print("🔌 Подключаюсь к БД брендов...")
print(f"   База: {db_config['database']} на {db_config['host']}:{db_config['port']}")

try:
    # Подключение к БД
    conn = psycopg2.connect(**db_config)
    cursor = conn.cursor()

    # Получаем данные
    query = "SELECT id, connect_brands, brand_block FROM ebay_my_brand ORDER BY id LIMIT 20"
    cursor.execute(query)
    rows = cursor.fetchall()

    print(f"\n📊 Найдено брендов в БД: {len(rows)}")
    print("=" * 80)

    for row in rows:
        id_value, connect_brands, brand_block = row

        print(f"\n🏷️ БРЕНД: {id_value}")
        print(f"   ✅ Разрешенные варианты ({len(connect_brands or [])} шт.):")
        if connect_brands:
            for brand in connect_brands[:5]:  # Первые 5
                print(f"      • {brand}")
            if len(connect_brands) > 5:
                print(f"      ... и еще {len(connect_brands) - 5}")
        else:
            print("      (пусто)")

        print(f"   🚫 Блок-слова ({len(brand_block or [])} шт.):")
        if brand_block:
            for word in brand_block[:3]:  # Первые 3
                print(f"      • {word}")
            if len(brand_block) > 3:
                print(f"      ... и еще {len(brand_block) - 3}")
        else:
            print("      (пусто)")

    # Статистика
    cursor.execute("SELECT COUNT(*) FROM ebay_my_brand")
    total = cursor.fetchone()[0]

    print("\n" + "=" * 80)
    print(f"📈 ИТОГО в БД: {total} брендов")

    cursor.close()
    conn.close()

except psycopg2.Error as e:
    print(f"❌ Ошибка подключения к БД: {e}")
except Exception as e:
    print(f"❌ Неожиданная ошибка: {e}")