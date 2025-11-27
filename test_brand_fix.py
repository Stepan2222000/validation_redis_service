#!/usr/bin/env python3
"""
Тестовый скрипт для проверки фикса валидации брендов.
Теперь сам ID бренда тоже считается валидным!
"""

import os
import sys
sys.path.insert(0, '/root/ebay/validation_redis_service/app')
sys.path.insert(0, '/root/ebay/validation_redis_service')

from components.children.BrandCacheLoader import run as load_brand_cache
from dotenv import load_dotenv

load_dotenv()

print("🔧 Тестируем фикс валидации брендов\n")
print("=" * 80)

# Загружаем кэш брендов
brand_cache_result = load_brand_cache(
    db_host=os.getenv("BRAND_DB_HOST"),
    db_port=int(os.getenv("BRAND_DB_PORT", 5432)),
    db_name=os.getenv("BRAND_DB_NAME"),
    db_user=os.getenv("BRAND_DB_USER"),
    db_password=os.getenv("BRAND_DB_PASSWORD")
)

brand_data = {item["id"]: item for item in brand_cache_result["data"]}

# Примеры для проверки
test_cases = [
    ("AUDI", ["AUDI", "Audi", "audi"]),
    ("BMW", ["BMW", "bmw", "Bmw"]),
    ("MERCEDES-BENZ", ["MERCEDES-BENZ", "Mercedes-Benz", "mercedes-benz"]),
    ("LAND-ROVER", ["LAND-ROVER", "Land-Rover", "land-rover"])
]

print("\n📊 РЕЗУЛЬТАТЫ ТЕСТА:")
print("-" * 80)

for brand_id, test_values in test_cases:
    if brand_id in brand_data:
        brand_config = brand_data[brand_id]

        # Старый способ (БЕЗ фикса)
        connect_brands_old = brand_config.get("connect_brands", [])

        # Новый способ (С фиксом)
        connect_brands_new = [brand_id] + connect_brands_old

        print(f"\n🏷️ Бренд: {brand_id}")
        print(f"   Старые разрешенные: {connect_brands_old[:3]}...")
        print(f"   Новые разрешенные: {connect_brands_new[:4]}...")

        print(f"\n   Тестовые значения:")
        for test_val in test_values:
            # Нормализация (как в коде)
            normalized_test = test_val.upper().replace(" ", "")

            # Проверка по старому
            found_old = any(
                cb.upper().replace(" ", "") in normalized_test
                for cb in connect_brands_old
            )

            # Проверка по новому
            found_new = any(
                cb.upper().replace(" ", "") in normalized_test
                for cb in connect_brands_new
            )

            if not found_old and found_new:
                print(f"      ✅ '{test_val}' - ТЕПЕРЬ ПРОЙДЕТ (раньше отклонялось)")
            elif found_old and found_new:
                print(f"      ✔️ '{test_val}' - проходило и раньше")
            else:
                print(f"      ❌ '{test_val}' - все еще не проходит")

print("\n" + "=" * 80)
print("💡 ВЫВОД:")
print("   С фиксом теперь принимаются объявления, где бренд = ID из БД")
print("   Например: 'AUDI', 'BMW', 'MERCEDES-BENZ' теперь валидны!")
print("   Это должно значительно снизить количество ложных отклонений.")