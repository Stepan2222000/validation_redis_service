#!/usr/bin/env python3
"""
Диагностика Redis - поиск всех стримов и ключей
"""
import redis
import os
from dotenv import load_dotenv

load_dotenv()

r = redis.Redis(
    host=os.getenv('REDIS_HOST'),
    port=int(os.getenv('REDIS_PORT')),
    password=os.getenv('REDIS_PASSWORD'),
    decode_responses=True
)

print("🔍 Диагностика Redis")
print("=" * 80)

# Проверка подключения
try:
    r.ping()
    print("✅ Подключение к Redis успешно")
except Exception as e:
    print(f"❌ Ошибка подключения: {e}")
    exit(1)

# Информация о сервере
info = r.info()
print(f"\n📊 Информация о Redis:")
print(f"  Версия: {info.get('redis_version')}")
print(f"  Всего ключей: {info.get('db0', {}).get('keys', 0) if 'db0' in info else 0}")
print(f"  Используемая память: {info.get('used_memory_human')}")

# Поиск стримов
print(f"\n🔍 Поиск всех стримов:")
stream_count = 0
for key in r.scan_iter(match="*", count=1000):
    key_type = r.type(key)
    if key_type == 'stream':
        stream_count += 1
        try:
            stream_info = r.xinfo_stream(key)
            print(f"\n  📨 Stream: {key}")
            print(f"     Длина: {stream_info['length']}")
            print(f"     Групп: {stream_info.get('groups', 0)}")

            # Проверка групп
            try:
                groups = r.xinfo_groups(key)
                for group in groups:
                    print(f"       Группа: {group['name']}")
                    print(f"         Consumers: {group['consumers']}")
                    print(f"         Pending: {group['pending']}")
            except:
                pass
        except Exception as e:
            print(f"  ⚠️  Stream: {key} (ошибка: {e})")

if stream_count == 0:
    print("  ⚠️  Стримы не найдены!")

# Поиск ключей со словом "ebay"
print(f"\n🔍 Ключи содержащие 'ebay':")
ebay_keys = list(r.scan_iter(match="*ebay*", count=1000))
if ebay_keys:
    for key in ebay_keys[:20]:  # Первые 20
        key_type = r.type(key)
        print(f"  • {key} ({key_type})")
    if len(ebay_keys) > 20:
        print(f"  ... и еще {len(ebay_keys) - 20} ключей")
else:
    print("  ⚠️  Ключи с 'ebay' не найдены")

# Поиск ключей со словом "validation"
print(f"\n🔍 Ключи содержащие 'validation':")
validation_keys = list(r.scan_iter(match="*validation*", count=1000))
if validation_keys:
    for key in validation_keys[:20]:
        key_type = r.type(key)
        print(f"  • {key} ({key_type})")
    if len(validation_keys) > 20:
        print(f"  ... и еще {len(validation_keys) - 20} ключей")
else:
    print("  ⚠️  Ключи с 'validation' не найдены")

# Поиск ключей со словом "stream"
print(f"\n🔍 Ключи содержащие 'stream':")
stream_keys = list(r.scan_iter(match="*stream*", count=1000))
if stream_keys:
    for key in stream_keys[:20]:
        key_type = r.type(key)
        print(f"  • {key} ({key_type})")
    if len(stream_keys) > 20:
        print(f"  ... и еще {len(stream_keys) - 20} ключей")
else:
    print("  ⚠️  Ключи со 'stream' не найдены")

# Проверка счетчика
counter_key = os.getenv('REDIS_COUNTER_KEY', 'redis_stream:sent_total')
if r.exists(counter_key):
    counter_value = r.get(counter_key)
    print(f"\n📊 Счетчик {counter_key}: {counter_value}")
else:
    print(f"\n⚠️  Счетчик {counter_key} не существует")

print("\n" + "=" * 80)
print("✅ Диагностика завершена")
