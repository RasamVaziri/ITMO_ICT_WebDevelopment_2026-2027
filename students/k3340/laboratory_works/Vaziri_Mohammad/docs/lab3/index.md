# ЛР3. Реализация серверной части на Django REST Framework

Вариант 6 — справочная система **«Распределение газет по почтовым отделениям»**. Код: `laboratory_work_3` (проект `press_service`, приложение `press`).

## Задание

В городские почтовые отделения поступают газеты, отпечатанные в разных типографиях. Необходимо хранить сведения о газетах (название, индекс издания, ФИО редактора, текущая цена экземпляра, периодичность), типографиях (название, адрес, статус работы и дата закрытия), почтовых отделениях (номер и адрес), схеме распределения тиражей и фактических поставках каждого выпуска. Требуется реализовать:

- регистрацию и токен-аутентификацию через **Djoser** с разграничением ролей (`operator`, `editor`, `printing`, `postal`, `viewer`);
- автоматическое ведение журнала смены индексов изданий (`IndexChange`) и фиксацию цены выпуска на момент выхода (`Issue`);
- атомарное закрытие типографии с перераспределением закреплённых тиражей и плановых поставок в действующие типографии без потери потребностей почтовых отделений;
- пять регламентированных аналитических запросов варианта 6, справку об издании и сводный отчёт о работе типографий за период;
- автогенерацию документации OpenAPI 3 / Swagger UI (`drf-spectacular`) и автоматические тесты.

## Модель данных

| Модель | Назначение | Основные поля и ограничения |
|---|---|---|
| `User` | пользователь (`AbstractUser`) | ФИО, телефон, роль (`operator`/`editor`/`printing`/`postal`/`viewer`), привязка к типографии или почтовому отделению |
| `Editor` | главный редактор | ФИО, телефон, связь `1:1` с `User` (необязательная) |
| `Newspaper` | газета | название, уникальный индекс, текущая цена, периодичность, `FK -> Editor` |
| `IndexChange` | журнал смены индекса | газета, старый индекс, новый индекс, время изменения |
| `Issue` | конкретный выпуск газеты | газета, порядковый номер (`UNIQUE(newspaper, number)`), дата выхода, цена выпуска |
| `PrintingHouse` | типография | название, адрес, телефон, статус (`active`/`closed`), дата закрытия |
| `PostOffice` | почтовое отделение | уникальный номер отделения, адрес, телефон |
| `Distribution` | схема распределения | газета, типография, почтовое отделение (`UNIQUE`), количество экз. на выпуск |
| `Shipment` | поставка выпуска | выпуск, типография, почтовое отделение (`UNIQUE`), количество, статус (`planned`/`shipped`/`received`), время отгрузки и приёмки |

## Ключевые бизнес-операции

### Выпуск очередного номера (`POST /api/issues/`)

При регистрации выпуска сервер в одной транзакции определяет следующий номер издания, копирует текущую цену газеты в `Issue.price` и формирует плановые записи `Shipment` по всем строкам схемы распределения в действующих типографиях:

```python
@transaction.atomic
def perform_create(self, serializer):
    newspaper = serializer.validated_data["newspaper"]
    last_num = Issue.objects.filter(newspaper=newspaper).aggregate(m=Max("number"))["m"] or 0
    issue = serializer.save(number=last_num + 1, price=newspaper.price)

    dist_rows = Distribution.objects.filter(
        newspaper=newspaper, printing_house__status=PrintingHouse.Status.ACTIVE
    )
    Shipment.objects.bulk_create([
        Shipment(
            issue=issue,
            printing_house=d.printing_house,
            post_office=d.post_office,
            quantity=d.quantity,
            status=Shipment.Status.PLANNED,
        )
        for d in dist_rows
    ])
```

### Закрытие типографии (`POST /api/printing-houses/{id}/close/`)

Операция выполняется внутри `transaction.atomic()` с блокировкой строк `select_for_update()`:

- если закрываемая типография является единственной действующей, возвращается `409 Conflict`;
- строки `Distribution` и плановые поставки `Shipment` с датой выпуска `>= closed_at` переносятся в указанную оператором или выбранную автоматически действующую типографию (при совпадении тройки `(газета, типография, отделение)` объёмы суммируются).

## Эндпоинты API

| Метод и маршрут | Описание |
|---|---|
| `POST /auth/users/`, `GET /auth/users/me/` | регистрация и профиль текущего пользователя (Djoser) |
| `POST /auth/token/login/`, `POST /auth/token/logout/` | вход по токену и отзыв токена |
| `/api/newspapers/`, `GET /api/newspapers/{id}/info/` | CRUD газет и карточка справки с журналом смены индексов |
| `/api/editors/`, `/api/printing-houses/`, `/api/post-offices/`, `/api/distribution/` | справочники и схема распределения |
| `POST /api/printing-houses/{id}/close/` | закрытие типографии с перераспределением тиражей |
| `/api/issues/`, `/api/shipments/` | выпуски и журнал поставок |
| `POST /api/shipments/{id}/ship/`, `POST /api/shipments/{id}/receive/` | отметка отгрузки (типография) и приёмки (почта) |
| `GET /api/queries/printing-addresses/?title=...` | Запрос 1: адреса печати газеты данного наименования |
| `GET /api/queries/top-editor/?printing_house=...` | Запрос 2: редактор газеты с максимальным тиражом в типографии |
| `GET /api/queries/post-offices-by-price/?price_gt=...` | Запрос 3: отделения, куда поступает газета дороже порога |
| `GET /api/queries/small-deliveries/?less_than=...` | Запрос 4: газеты и отделения с поставкой меньше порога |
| `GET /api/queries/destinations/?newspaper=...&address=...` | Запрос 5: куда поступает газета, печатаемая по адресу |
| `GET /api/reports/printing-houses/?date_from=...&date_to=...` | сводный отчёт о работе типографий за период |
| `GET /api/schema/`, `GET /api/docs/` | схема OpenAPI 3 и Swagger UI |

## Запуск и проверка тестов

```bash
cd laboratory_work_3
pip install -r requirements.txt
python manage.py makemigrations press
python manage.py migrate
python manage.py seed_press
python manage.py test
python manage.py runserver 8000
```
