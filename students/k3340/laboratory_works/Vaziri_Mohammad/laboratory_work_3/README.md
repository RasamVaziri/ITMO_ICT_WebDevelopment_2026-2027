# Лабораторная работа № 3 — Серверная часть (Django REST Framework + Djoser)

**Студент:** Вазири Могим Мохаммад Хоссейн  
**Группа:** K3340  
**Вариант 6:** Справочная система «Распределение газет по почтовым отделениям»

## Стек технологий
- Python 3.10+, Django 5.2
- Django REST Framework (`djangorestframework`)
- Аутентификация по токенам и регистрация пользователей: `djoser` (`rest_framework.authtoken`)
- Автодокументация OpenAPI 3 / Swagger UI: `drf-spectacular`
- Поддержка CORS для клиентского приложения на Vue 3: `django-cors-headers`
- СУБД: PostgreSQL (через переменные окружения `DB_ENGINE=postgres`) или SQLite по умолчанию для локальной проверки и автотестов.

## Быстрый запуск
```powershell
cd students/k3340/laboratory_works/Vaziri_Mohammad/laboratory_work_3
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python manage.py makemigrations press
python manage.py migrate
python manage.py seed_press
python manage.py test
python manage.py runserver 8000
```

## Демонстрационные учётные записи (`seed_press`)
Пароль для всех демонстрационных аккаунтов задаётся переменной `PRESS_DEMO_PASS` (по умолчанию формируется в `seed_press.py`):
- `operator` — Оператор справочной системы (полный доступ, закрытие типографий с переносом тиражей)
- `editor_sokolov` — Главный редактор газеты «Невский вестник» (изменение цены/индекса своих изданий, выпуск номеров)
- `print_neva` — Сотрудник типографии «Печатный двор Нева» (отметка отгрузки поставок своей типографии)
- `post_190000` — Сотрудник почтового отделения № 190000 (подтверждение получения поставок своего отделения)
- `reader` — Читатель (режим просмотра справочника, аналитических запросов и отчётов)

## Основные маршруты API
- **Аутентификация (Djoser):**
  - `POST /auth/users/` — регистрация нового пользователя
  - `GET /auth/users/me/` — профиль текущего пользователя и его роль
  - `POST /auth/token/login/` — вход и получение токена
  - `POST /auth/token/logout/` — выход и отзыв токена
- **Справочники и бизнес-операции:**
  - `/api/newspapers/`, `GET /api/newspapers/{id}/info/` (справка об индексе, цене и истории смены индекса)
  - `/api/editors/`, `/api/index-changes/`
  - `/api/issues/` (`POST` автоматически присваивает очередной номер выпуска, фиксирует текущую цену газеты и создаёт плановые поставки по схеме распределения)
  - `/api/printing-houses/`, `POST /api/printing-houses/{id}/close/` (атомарное закрытие типографии с перераспределением тиражей и плановых поставок; возвращает `409 Conflict` при попытке закрыть последнюю действующую типографию)
  - `/api/post-offices/`, `/api/distribution/`
  - `/api/shipments/`, `POST /api/shipments/{id}/ship/`, `POST /api/shipments/{id}/receive/`
- **Аналитические запросы варианта 6 и сводный отчёт:**
  1. `GET /api/queries/printing-addresses/?title=...`
  2. `GET /api/queries/top-editor/?printing_house=...`
  3. `GET /api/queries/post-offices-by-price/?price_gt=...`
  4. `GET /api/queries/small-deliveries/?less_than=...`
  5. `GET /api/queries/destinations/?newspaper=...&address=...`
  6. `GET /api/reports/printing-houses/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD`
- **Документация OpenAPI:**
  - `GET /api/schema/` — схема OpenAPI 3
  - `GET /api/docs/` — интерактивный интерфейс Swagger UI
