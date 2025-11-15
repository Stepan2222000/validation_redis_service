# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Говори со мной только по русски

## Project Overview

This is a Redis Stream-based validation service for eBay listings written in Python. It continuously consumes messages from Redis Stream, validates them through a 4-barrier algorithm, performs database lookups, and sends Telegram notifications for valid listings.

**Primary Purpose**: Filter eBay auto parts listings to identify genuine OEM parts and reject replicas/aftermarket items.

## Development Commands

### Running the Service

**Local run:**
```bash
python app/runner.py
```

**Docker build:**
```bash
docker build -t validation-app .
```

**Docker run:**
```bash
docker run --rm --env-file .env validation-app
```

**Docker Compose:**
```bash
docker-compose up
```

### Dependencies

Install Python dependencies:
```bash
pip install -r requirements.txt
```

**Required packages**: redis, psycopg2-binary, asyncpg, python-dotenv, aiohttp, tqdm, pyTelegramBotAPI

## Architecture

### Component-Based Design (KISS Principle)

The codebase uses a **component architecture** with strict separation of concerns:

- **Parent components** ([app/components/](app/components/)): Coordinate workflows, can import child components, **cannot** import other parents
- **Child components** ([app/components/children/](app/components/children/)): Atomic operations, **cannot** import other components (parent or child), are reused across multiple parents
- **Utilities**: Only [logger.py](app/logger.py) is allowed as a shared utility

**Entry point**: [app/runner.py](app/runner.py) → [app/components/MainParent.py](app/components/MainParent.py) → child components

### Component Format

Each component follows a standard structure with a docstring containing:
- `Description`: What the component does
- `Role`: `parent` or `children`
- `Input`: Parameter types and descriptions
- `Output`: Return value types
- `Realization_parts`: Step-by-step implementation logic
- `Uses`: (parent only) List of child components used, e.g., `[[ChildComponent1]]`
- `Details`: Additional implementation notes

**Every component MUST have a single `run()` function** as the entry point. Internal logic should be split into private functions (prefixed with `_`).

### Core Data Flow

1. **SimpleRedisStreamDaemon** continuously reads from Redis Stream (with consumer group)
2. Messages are passed via `asyncio.Queue` to **MainParent**
3. **MainParent** orchestrates validation pipeline:
   - **MessageValidator**: Basic field validation
   - **CacheSearchDaemon**: Lookup articles in smart database cache
   - **ShablonFirst**: 4-barrier validation algorithm (condition, location, brand, article, price)
   - **TelegramNotifier**: Send notifications based on `TELEGRAM_NOTIFY_MODE`
4. Results logged to multiple trace files for analysis

### Key Child Components

- **DatabaseCacheLoader**: Pre-loads smart database into memory (article lookups)
- **BrandCacheLoader**: Pre-loads brand data with blocklists
- **PriceViewCacheLoader**: Pre-loads price ranges from ebay_admin.parts_prices
- **CacheSearchDaemon**: In-memory search for articles (returns brands, articles, smart_code)
- **MessageValidator**: Validates required fields (condition, Brand, query, etc.)
- **ShablonFirst**: 4-barrier validation (condition check → location check → brand match → article match → price check)
- **SimpleRedisStreamDaemon**: Async Redis Stream consumer using `XREADGROUP`
- **TelegramNotifier**: Sends formatted messages via Telegram Bot API

## Configuration (.env)

All configuration is environment-driven. Key variables:

### Redis Settings
- `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`: Connection parameters
- `REDIS_STREAM_KEY`: Stream name (default: `ebay_validation_stream`)
- `REDIS_CONSUMER_GROUP`, `REDIS_CONSUMER_NAME`: Consumer group setup
- `REDIS_BATCH_SIZE`: Messages per read (default: 10)
- `REDIS_BLOCK_MS`: Block timeout in milliseconds (default: 5000)

### Database Connections
- **Main DB (parts_admin)**: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- **Brand DB (ebay_admin)**: `BRAND_DB_*` variables
- **Price DB (ebay_admin)**: `EBAY_ADMIN_*` variables

### Validation Settings
- `REQUIRED_FIELDS`: Comma-separated required fields (e.g., `condition,Brand,query`)
- `ARTICLE_FIELDS`: Fields to search for article numbers (e.g., `SKU,MPN,Manufacturer Part Number`)
- `BRAND_FIELDS`: Fields containing brand names (e.g., `Brand,Marca`)
- `BLOCKED_LOCATIONS`: Comma-separated locations to reject (e.g., `China,Vietnam`)
- `GLOBAL_BLOCK_WORDS`: Comma-separated keywords to reject in titles (e.g., `REPLICA,AFTERMARKET`)

### Logging & Debugging
- `DEBUG`: Set to `true` for verbose logging
- `CLEAN_OUTPUT`: Set to `true` for minimal colored terminal output
- `SHABLON_TRACE`: Set to `1` to enable detailed ShablonFirst step logging
- `SHABLON_TRACE_FILE`: Path for shablon trace log (default: `/app/logs/shablon_trace.log`)
- `VALIDATION_RESULTS_LOG`: Path for validation results log
- `DEDUPE_TRACE_LOG`: Path for deduplication events log

### Telegram Notifications
- `TELEGRAM_BOT_TOKEN`: Bot token from BotFather
- `TELEGRAM_CHAT_ID`: Target chat ID
- `TELEGRAM_NOTIFY_MODE`: `off` | `passed` | `all` (controls which results to send)

### Deduplication
- `DEDUPE_TTL_SECONDS`: Time-to-live for duplicate listing detection (default: 86400 = 1 day)

## Component Development Rules

**When creating or modifying components:**

1. **Identify role first**: Is this parent (coordinates) or child (atomic operation)?
2. **File location**:
   - Parent: `app/components/YourComponent.py`
   - Child: `app/components/children/YourComponent.py`
3. **Imports**:
   - Parent can: `from components.children.XXX import run`
   - Child can: only external libraries + logger
   - Both can: `from logger import get_logger`, `from dotenv import load_dotenv`
4. **Single entry point**: Every component has one `run()` function
5. **Type hints**: Always use type annotations for parameters and return values
6. **Documentation**: Include complete docstring with all standard sections
7. **Logging**: Use `logger = get_logger(__name__)` for all logging

**Async Components:**
- Use `async def run()` for I/O-bound operations (Redis, DB, HTTP)
- Never block event loop with `time.sleep()` - use `await asyncio.sleep()`
- Use `asyncio.gather()` for parallel operations

## ShablonFirst 4-Barrier Validation

The core validation logic ([ShablonFirst.py](app/components/children/ShablonFirst.py)) implements 4 sequential checks:

1. **Condition Barrier**: Reject if condition is "For parts or not working"
2. **Location Barrier**: Reject if location matches `BLOCKED_LOCATIONS` (case-insensitive)
3. **Brand Barrier**:
   - Find main brand in brand_cache
   - Check against blocklist (blocked_brand field)
   - Normalize and match listing brand against connected brands (connect_brands)
4. **Article Barrier**:
   - Extract articles from listing using `ARTICLE_FIELDS`
   - Normalize both listing articles and smart DB articles
   - Match using substring/fuzzy logic
5. **Price Barrier**:
   - Lookup minimum price from Price_view cache using matched smart_code
   - Reject if listing price (without delivery) < min_price

**Normalization**: uppercase + remove all non-alphanumeric except spaces

## Logging Strategy

The service produces multiple log files for different purposes:

- **application.log**: General application logs (INFO level by default)
- **shablon_trace.log**: Detailed step-by-step validation traces (JSON format)
- **validation_results.log**: Final status for each listing (structured format)
- **dedupe_trace.log**: Deduplication events (first seen vs skipped)

All logs inside container are written to `/app/logs/` which is mounted to host via docker-compose volume.

## Testing Redis Stream

To manually test the service, push messages to Redis Stream:

```bash
redis-cli -h <REDIS_HOST> -p <REDIS_PORT> -a <REDIS_PASSWORD>
XADD ebay_validation_stream * data '{"123456": {"condition": "New", "Brand": "Bosch", "query": "0280140516", "title": "OEM Fuel Injector", "price": "50"}}'
```

The message format is: `{listing_id: {field: value, ...}}`

## Important Notes

- **The service auto-creates consumer groups** if they don't exist (using `XGROUP CREATE` with `id='$'`)
- **Deduplication**: Listings are checked against Redis keys `dedupe:listing:{listing_id}` with TTL
- **Caches are pre-loaded once** at startup into memory (no runtime DB queries for lookups)
- **The service runs indefinitely** until interrupted with Ctrl+C
- **All components are in Russian comments** - this is intentional for the original team

## Common Pitfalls

- Don't import parent components from other parents (violates architecture)
- Don't import any components from child components (must be atomic)
- Don't forget to add both `content` and `activeForm` in component docstrings
- Don't use `time.sleep()` in async contexts (blocks event loop)
- Don't hardcode configuration - always use `.env` variables
- Don't modify component architecture without understanding the KISS principle in [COMPONENT_ARCHITECTURE_BRIEF.md](app/components/COMPONENT_ARCHITECTURE_BRIEF.md)
