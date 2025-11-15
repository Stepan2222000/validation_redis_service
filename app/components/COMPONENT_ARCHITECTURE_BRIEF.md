# Компонентная архитектура - Краткое руководство

## Принцип KISS (Keep It Simple, Stupid)

> **Главное правило: Простота превыше всего!**
> 
> Компонент - это обычный Python файл с описанием. Никакой сложной компиляции, магии или лишних абстракций.

---

## Основные концепции

### Роли компонентов

**Parent компоненты** (`components/`)
- Координируют работу дочерних компонентов
- Могут импортировать child компоненты
- НЕ могут импортировать другие parent

**Child компоненты** (`components/children/`)
- Выполняют атомарные операции  
- НЕ могут импортировать другие компоненты
- Максимально независимы
- **Переиспользуются разными parent компонентами**

### Структура проекта

```
project/
├── components/                # Parent компоненты
│   ├── Pipeline.py
│   └── children/             # Child компоненты
│       ├── Parser.py
│       └── Validator.py
├── logger.py                 # Утилита логирования
├── .env                      # Переменные окружения
└── main.py                   # Точка входа приложения
```

### Цепочка выполнения
```
main.py → Parent компоненты → Child компоненты
```

**main.py** - точка входа, импортирует и запускает parent компоненты  
**Parent** - координируют логику, вызывают child компоненты  
**Child** - выполняют конкретные задачи, возвращают результат

---

## Workflow процесс разработки

**⚠️ ВАЖНО: Правильный порядок работы**

1. **Анализ** → Изучите существующие компоненты
2. **Планирование** → Определите роль нового компонента  
3. **Реализация** → Создайте .py файл с описанием
4. **Интеграция** → Импортируйте в parent компонентах

> 💡 **Всегда начинайте с понимания текущей структуры проекта!**

---

## Принцип единой точки входа/выхода

**✅ Рекомендуется:** Разделение логики на функции
```python
def run(input_data: InputType) -> OutputType:
    """Главная функция - единая точка входа"""
    # Разбиваем логику на понятные части
    validated_data = _validate_input(input_data)
    processed_data = _process_data(validated_data)
    result = _format_output(processed_data)
    return result

def _validate_input(data):
    """Валидация входных данных"""
    # логика валидации
    return data

def _process_data(data):
    """Основная обработка данных"""
    # логика обработки
    return data

def _format_output(data):
    """Форматирование результата"""
    # логика форматирования
    return data
```

**✅ Принцип:** 
- **Одна главная функция** `run()` - единая точка входа в компонент
- **Разбивайте логику** на отдельные функции для читаемости
- **Приватные функции** (с `_`) для внутренней логики

**⚠️ Допустимо:** Несколько функций, если обосновано

---

## Формат компонента

```python
"""
Description: Что делает компонент

Role: parent или children

Input:
- param1: Type (описание)

Output:
- result: Type (описание)

Realization_parts:
1. Шаг 1
2. Шаг 2
3. Шаг 3

Uses: [[ChildComponent1]] [[ChildComponent2]]  # только для parent

Details:
- Дополнительные особенности
"""

from typing import Dict, Any
from logger import get_logger

def run(param1: str) -> Dict[str, Any]:
    """Основная функция компонента"""
    logger = get_logger(__name__)
    
    # Логика компонента
    result = {"processed": param1}
    return result
```

---

## Правила импортов

### Parent компоненты
- ✅ `from components.children.XXX import ...`
- ✅ `from logger import ...`
- ✅ `from dotenv import load_dotenv`
- ❌ `from components.OtherParent import ...`

### Child компоненты  
- ✅ `import json, requests, pandas` (внешние библиотеки)
- ✅ `from logger import ...`
- ✅ `from dotenv import load_dotenv`
- ❌ Любые другие компоненты

---

## Работа с .env

```python
from dotenv import load_dotenv
import os

load_dotenv()

def run(endpoint: str) -> dict:
    api_key = os.getenv('API_KEY')
    # используем переменную
```

---

## Асинхронные компоненты

```python
async def run(data: List[str]) -> List[dict]:
    """Async компонент"""
    tasks = [process_item(item) for item in data]
    results = await asyncio.gather(*tasks)
    return results

# Sync обертка при необходимости
def run_sync(data: List[str]) -> List[dict]:
    return asyncio.run(run(data))
```

**Когда использовать:** I/O операции, HTTP запросы, работа с БД

**⚠️ ВАЖНО для async:**
- НЕ блокируйте event loop синхронными операциями
- Используйте `await asyncio.sleep()` вместо `time.sleep()`
- Для CPU-intensive задач рассмотрите `asyncio.to_thread()`

---

## Утилиты

**Разрешенные:** только `logger`

```python
# В любом компоненте
from logger import get_logger

def run(data):
    logger = get_logger(__name__)
    logger.info("Начало обработки")
```

---

## Быстрый чеклист

### Создание компонента:
- [ ] Определить роль (parent/children)
- [ ] Создать .py файл в нужной папке
- [ ] Добавить описательный блок со всеми секциями
- [ ] **Создать главную функцию** `run()` как точку входа + разбить логику на функции
- [ ] Соблюсти правила импортов
- [ ] Добавить типизацию
- [ ] Добавить логирование

### Использование:
- [ ] Импортировать нужные функции
- [ ] Настроить .env при необходимости
- [ ] Обработать исключения

---

## Золотые правила

1. **KISS** - делайте просто, не усложняйте
2. **Одна ответственность** - один компонент = одна задача  
3. **Единая точка входа** - главная функция `run()` + разбивка логики на функции
4. **Четкие границы** - строго соблюдайте правила импортов
5. **Переиспользование** - child компоненты используются разными parent
6. **Анализ сначала** - всегда изучайте существующую структуру перед началом
7. **Документируйте сразу** - описание пишется вместе с кодом

> 💡 **Помните:** Компонент - это просто Python файл с хорошим описанием!

---

## Мини-пример

**Child компонент:**
```python
"""
Description: Валидация email адресов
Role: children  
Input:
- email: str (email для проверки)
Output:
- is_valid: bool (результат валидации)
"""

import re

def run(email: str) -> dict:
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    is_valid = bool(re.match(pattern, email))
    return {"is_valid": is_valid}
```

**Parent компонент:**
```python
"""
Description: Обработка пользователей
Role: parent
Uses: [[EmailValidator]]
"""

from components.children.EmailValidator import run as validate_email

def run(user_data: dict) -> dict:
    # Валидируем email через child компонент
    validation = validate_email(user_data["email"])
    
    return {
        "user_id": user_data["id"],
        "email_valid": validation["is_valid"]
    }
```

Вот и всё! Простая, понятная архитектура без лишних сложностей.