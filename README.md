# Kronyr

Django-микросервис для аналитики Telegram-каналов и групп: поиск, подключение собственного Telegram-аккаунта (через Telethon), сбор метрик во времени и их визуализация через Chart.js. Построен в паре с проектом **Riebook** как пример межсервисного взаимодействия через REST API.

---

## Архитектурная диаграмма

```mermaid
flowchart TB
    subgraph Client["Клиент"]
        Browser["Браузер (кастомный dark UI)"]
        API_Client["Внешний сервис / Riebook"]
    end

    subgraph Edge["Edge"]
        Nginx["NGINX<br/>reverse proxy + static/media"]
    end

    subgraph App["Django App (Gunicorn)"]
        Django["Django 6.1 + DRF"]
        Auth["JWT Auth<br/>(SimpleJWT)"]
        Views["CBV Views<br/>(List/Detail/Create/Refresh)"]
        API["DRF ViewSets<br/>/api/channels/, /api/groups/"]
        Perm["Permissions<br/>IsAnalyticsManager"]
        Telethon["TelegramAnalyticsClient<br/>(Telethon-сессия на пользователя)"]
        Swagger["drf-spectacular<br/>/api/docs/ (Swagger UI)"]
    end

    subgraph Async["Асинхронные задачи"]
        Celery["Celery Worker"]
        Beat["Celery Beat<br/>(периодический refresh метрик)"]
    end

    subgraph Data["Данные"]
        PG[("PostgreSQL<br/>основная БД")]
        Redis[("Redis<br/>Celery broker/backend + кеш")]
    end

    subgraph External["Внешние сервисы"]
        TG["Telegram API<br/>(MTProto через Telethon)"]
        Sentry["Sentry<br/>error monitoring"]
    end

    Browser --> Nginx
    API_Client -->|JWT| Nginx
    Nginx --> Django

    Django --> Auth
    Django --> Views
    Django --> API
    API --> Perm
    Views --> Telethon
    API --> Telethon
    Django --> Swagger

    Telethon -->|MTProto| TG

    Django -->|ORM| PG
    Django -->|cache / sessions| Redis
    Django -->|enqueue| Celery
    Celery --> Redis
    Beat --> Celery
    Celery -->|snapshot метрик| Telethon
    Celery -->|write| PG

    Django -.->|errors| Sentry
    Celery -.->|errors| Sentry
```

**Ключевая идея потока данных:** пользователь ищет канал/группу → `TelegramAnalyticsClient` обращается к Telegram API через Telethon-сессию, привязанную к пользователю → результат сохраняется как `TelegramChannels`/`TelegramGroups` + первый снимок `ChannelMetric`/`GroupMetric` → дальнейшие обновления происходят вручную (кнопка «Обновить») или периодически через Celery Beat.

---

## Технологический стек

| Категория           | Технология                                   |
|----------------------|------------------------------------------------|
| Backend               | Django 6.1, Django REST Framework             |
| Авторизация           | JWT (`djangorestframework-simplejwt`), кастомная `accounts.User` модель |
| Telegram-интеграция   | Telethon (MTProto client, сессия на пользователя) |
| База данных           | PostgreSQL 16                                  |
| Кеш / брокер задач    | Redis                                          |
| Фоновые задачи        | Celery + Celery Beat                           |
| Веб-сервер            | Gunicorn + NGINX (reverse proxy)               |
| Контейнеризация       | Docker, Docker Compose                         |
| API-документация      | drf-spectacular (OpenAPI 3 + Swagger UI)       |
| Мониторинг ошибок     | Sentry                                         |
| Фронтенд              | Кастомный dark UI (`kr-*` CSS-классы) + Chart.js |
| Тесты                 | Django TestCase / APITestCase, `coverage.py`   |
| i18n                  | Django i18n (RU / UK, `.po`/`.mo`)             |

---

## Основной функционал

- 🔍 **Поиск** канала/группы по username, ссылке или числовому ID
- ➕ **Добавление в отслеживание** — автоматическое подтягивание названия, описания и первого снимка метрик из Telegram
- 📊 **Детальная страница** канала/группы с графиками динамики (Chart.js): подписчики, просмотры, вовлечённость
- 🔄 **Обновление метрик** — вручную через кнопку или автоматически через Celery Beat
- 🔐 **Telegram OAuth-подобный флоу**: телефон → код подтверждения → 2FA-пароль (при необходимости)
- 🔑 **REST API** с JWT-авторизацией и разграничением прав (`IsAnalyticsManager` — read для всех авторизованных, write только для группы `Analytics Managers` и суперюзеров)
- 📚 **Автогенерируемая API-документация** (OpenAPI/Swagger)

---

## Структура проекта

```
Kronyr/
├── accounts/                  # кастомная User-модель, permissions, signals
├── analytics/                 # модели метрик (ChannelMetric, GroupMetric)
├── functions_kronyr/          # основная бизнес-логика
│   ├── services/
│   │   └── telegram_client.py # TelegramAnalyticsClient (обёртка над Telethon)
│   ├── forms.py
│   ├── models.py              # TelegramChannels, TelegramGroups, TelegramSession
│   ├── serializers.py
│   ├── views.py                # CBV + DRF ViewSets
│   ├── urls.py
│   └── templates/
├── main_kronyr/                # settings, root urls, celery.py
│   └── settings/                # base / development / production
├── nginx/                      # nginx.conf для продакшн-контейнера
├── docker-compose.yml
├── Dockerfile
├── entrypoint.sh
├── requirements.txt
└── manage.py
```

---

## Быстрый старт (Docker Compose)

### 1. Клонирование и переменные окружения

```bash
git clone <repo_url> Kronyr
cd Kronyr
cp .env.example .env   # если есть пример; иначе создайте .env вручную
```

Минимально необходимые переменные в `.env`:

```env
DEBUG=True
SECRET_KEY=django-insecure-change-me
DJANGO_SETTINGS_MODULE=main_kronyr.settings.development

POSTGRES_DB=kronyr
POSTGRES_USER=kronyr
POSTGRES_PASSWORD=kronyr
DATABASE_URL=postgres://kronyr:kronyr@db:5432/kronyr

REDIS_URL=redis://redis:6379/0

TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash

SENTRY_DSN=            # опционально, оставьте пустым чтобы выключить
```

> ⚠️ `TELEGRAM_API_ID`/`TELEGRAM_API_HASH` получаются на https://my.telegram.org — без них не заработает ни один Telegram-функционал.

### 2. Поднять инфраструктуру

```bash
docker compose up -d --build
```

Это поднимет: `db` (PostgreSQL), `redis`, Django-приложение (Gunicorn), Celery worker, Celery beat и NGINX (в зависимости от того, какие сервисы описаны в вашем `docker-compose.yml`).

### 3. Миграции и суперюзер

```bash
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

### 4. Проверка

- Приложение: http://127.0.0.1:8000/
- Админка: http://127.0.0.1:8000/admin/ (но лучше зарегестироватся в телеграмме )
- Swagger UI: http://127.0.0.1:8000/api/docs/

---

## Локальный запуск без Docker (разработка)

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/macOS

pip install -r requirements.txt

# поднять только БД и Redis в Docker, приложение — локально
docker compose up -d db redis

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

В отдельных терминалах — при необходимости фоновых задач:

```bash
celery -A main_kronyr worker -l info
celery -A main_kronyr beat -l info
```

---

## Тесты и покрытие

```bash
coverage run --source='.' manage.py test
coverage report -m
```

Текущее покрытие: **≥ 70%** (требование задания выполнено — модели, formы, CBV-вьюхи, DRF API, JWT-авторизация и permissions покрыты unit- и integration-тестами).

Тесты разложены по приложениям:

- `accounts/test_accounts.py` — модель User, permissions
- `analytics/test_analytics.py` — модели метрик
- `functions_kronyr/test_functions_kronyr.py` — formы, auth flow, CBV, DRF API

---

## API документация

Автоматическая OpenAPI 3 документация сгенерирована через `drf-spectacular`:

| Endpoint            | Описание                        |
|-----------------------|------------------------------------|
| `/api/schema/`          | Сырая OpenAPI-схема (JSON/YAML)   |
| `/api/docs/`             | Swagger UI (интерактивная документация) |

### Основные REST-эндпоинты

| Метод  | URL                          | Описание                                  | Права доступа           |
|--------|--------------------------------|------------------------------------------------|---------------------------|
| POST   | `/api/token/`                    | Получить JWT access/refresh токены            | Публичный                 |
| POST   | `/api/token/refresh/`            | Обновить access токен                          | Публичный                 |
| POST   | `/api/token/logout/`             | Blacklist refresh токена                       | Аутентифицированный       |
| GET    | `/api/channels/`                  | Список каналов пользователя                    | Аутентифицированный (read)|
| POST   | `/api/channels/`                  | Добавить канал (fetch из Telegram)             | `Analytics Managers`      |
| GET    | `/api/channels/{id}/`             | Детали канала + метрики                        | Аутентифицированный (read)|
| DELETE | `/api/channels/{id}/`             | Удалить канал                                  | `Analytics Managers`      |
| POST   | `/api/channels/{id}/refresh/`     | Обновить снимок метрик                         | `Analytics Managers`      |
| GET/POST/DELETE | `/api/groups/...`        | Аналогично каналам, для групп                  | Аналогично                 |

Авторизация: заголовок `Authorization: Bearer <access_token>` в каждом запросе.

---

## Мониторинг ошибок (Sentry)

Если `SENTRY_DSN` задан в `.env`, все необработанные исключения в Django и Celery автоматически отправляются в Sentry. Для локальной разработки оставьте переменную пустой — интеграция самостоятельно отключится.

---

## Использование Kronyr другим сервисом (Riebook)

Kronyr спроектирован так, чтобы отдавать данные не только своему собственному UI, но и внешним сервисам через REST API. В рамках учебного задания это демонстрируется на примере проекта **Riebook** (интернет-магазин книг), который отображает на главной странице живую статистику Telegram-канала магазина.

### Как Riebook использует Kronyr

```mermaid
sequenceDiagram
    participant Riebook as Riebook (внешний клиент)
    participant Kronyr as Kronyr API
    participant DB as PostgreSQL

    Riebook->>Kronyr: POST /api/token/ (username, password)
    Kronyr-->>Riebook: access + refresh JWT

    Riebook->>Kronyr: GET /api/channels/1/ (Bearer access)
    Kronyr->>DB: SELECT канал + последний ChannelMetric
    DB-->>Kronyr: данные канала
    Kronyr-->>Riebook: 200 OK + JSON (подписчики, вовлечённость)
```

Со стороны Kronyr для этого нужен:
- **служебный пользователь** (например, `riebook_service`), который является **владельцем (`owner`)** канала, чью статистику показывает Riebook;
- рабочий эндпоинт `GET /api/channels/{id}/`, отдающий последний снимок метрик (`ChannelMetric`) в JSON;
- права доступа `IsAnalyticsManager` (read разрешён любому аутентифицированному пользователю, значит для чтения own-канала JWT-токена достаточно).

Никакого специального кода "для Riebook" в Kronyr не требуется — это стандартный DRF API, который в состоянии читать любой внешний клиент со своим JWT-токеном.

### Настройка служебного пользователя для внешнего клиента

```bash
python manage.py createsuperuser --username riebook_service
# или создать обычного пользователя и добавить владельцем нужного канала через админку/скрипт
```

Убедитесь, что канал с нужным `id` в БД Kronyr принадлежит именно этому пользователю (`owner=riebook_service`) — иначе API вернёт 403/404 при попытке чтения из-под его токена.

---

## Как всё проверить целиком (end-to-end чек-лист)

### 1. Kronyr поднят и доступен отдельно от Riebook

```bash
# в папке Kronyr, порт ОБЯЗАТЕЛЬНО не 8000, если Riebook уже занял его
python manage.py runserver 8001
```
Ожидаем в консоли: `Starting development server at http://127.0.0.1:8001/`, без ошибок при системных проверках.

### 2. Служебный пользователь существует и владеет каналом

```bash
python manage.py shell -c "
from functions_kronyr.models import TelegramChannels
from accounts.models import User
u = User.objects.get(username='riebook_service')
print(TelegramChannels.objects.filter(owner=u))
"
```
Список не должен быть пустым — если пуст, канал нужно добавить/переназначить владельца.

### 3. Получение JWT-токена работает

```bash
curl -X POST http://127.0.0.1:8001/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "riebook_service", "password": "ПАРОЛЬ"}'
```
Ожидаем `200 OK` и JSON `{"refresh": "...", "access": "eyJ..."}`. Если `401` — неверный логин/пароль или пользователь не существует.

### 4. Эндпоинт канала отвечает нужными данными

```bash
curl http://127.0.0.1:8001/api/channels/1/ \
  -H "Authorization: Bearer <access_token>"
```
Ожидаем `200 OK` и JSON со статистикой (подписчики, вовлечённость и т.п.), а не `403`/`404`.

### 5. Riebook настроен на правильный адрес и токен

Проверить `.env` Riebook:
```env
KRONYR_API_URL=http://127.0.0.1:8001
KRONYR_SERVICE_TOKEN=<тот самый access-токен из шага 3>
KRONYR_CHANNEL_ID=1
```
⚠️ `access`-токен из SimpleJWT обычно короткоживущий (минуты/часы) — если `.env` давно не обновлялся, запрос из Riebook будет падать по `401`, даже если всё остальное настроено верно. Для учебной демонстрации это нормально, для прод-сценария так делать не стоит (нужен refresh-flow или отдельный долгоживущий service-токен).

### 6. Проверка со стороны Riebook

- Открыть главную страницу Riebook в браузере — виджет со статистикой должен отображаться.
- В логе **Kronyr** должен появиться входящий `GET /api/channels/1/ -> 200`.
- В `logs/django.log` **Riebook** не должно быть ошибок от логгера `booksite_functions`, связанных с `kronyr_client`.

### 7. Проверка отказоустойчивости (graceful degradation)

Специально сломать интеграцию и убедиться, что Riebook не падает целиком:
```bash
# остановить Kronyr (Ctrl+C в его терминале)
```
Открыть главную страницу Riebook — она должна загрузиться нормально, просто без виджета статистики. В `logs/django.log` Riebook должна появиться запись об ошибке (timeout/connection refused), но без 500-й ошибки на странице.

### 8. Проверка кеша

Запустить Kronyr обратно, обновить главную страницу Riebook дважды подряд:
- первый запрос — заметно медленнее (реальный HTTP-вызов к Kronyr);
- второй запрос (в пределах 15 минут) — почти мгновенный (данные из Redis, к Kronyr не ходили).

Если оба запроса одинаково быстрые с самого начала — либо кеш уже был тёплый от предыдущего теста, либо кеш не подключён вовсе (стоит проверить `CACHES` в `settings.py` Riebook и что Redis реально запущен).
