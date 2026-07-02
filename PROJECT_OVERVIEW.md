# Как работает проект

Проект - веб-приложение для генерации акта внутреннего перемещения. Пользователь выбирает оборудование и сотрудников в React-интерфейсе, backend читает данные из `MOL.xlsx`, заполняет Excel-шаблон `akt-template.xlsx`, конвертирует его в PDF и отдает файл на скачивание. Отдельно есть AI-сервис, который помогает искать данные в `MOL.xlsx` через текстовый запрос.

## Общая схема

```text
Browser
  |
  | HTTP через axios
  v
Frontend React/Vite :5173
  |
  | /api/*
  v
Backend FastAPI + Django ASGI :8000
  |
  | читает/пишет файлы
  v
входные данные/MOL.xlsx
входные данные/akt-template.xlsx

Backend /api/assistant
  |
  | HTTP к llm_service
  v
LLM service FastAPI :8001
  |
  | запросы к модели
  v
Ollama :11434
```

## Основные папки

- `frontend/` - клиентское приложение на React + Vite. Здесь форма, подсказки, загрузка `MOL.xlsx`, кнопка генерации PDF и блок AI-ассистента.
- `backend/` - основной API. Внутри одновременно подняты FastAPI-эндпоинты и Django ASGI-приложение.
- `llm_service/` - отдельный сервис для AI-ассистента. Он читает `MOL.xlsx`, фильтрует строки и отправляет компактный контекст в Ollama.
- `входные данные/` - общая папка с Excel-файлами: база `MOL.xlsx` и шаблон `akt-template.xlsx`.
- `emploeeys-filter/` - вспомогательная/отдельная папка с Excel-файлами и скриптом, не участвует в основном HTTP-потоке приложения.

## Docker и связь контейнеров

Файл `docker-compose.yml` поднимает четыре сервиса:

- `frontend` - собирает React-приложение, доступно на `http://localhost:5173`.
- `backend` - основной API, доступен на `http://localhost:8000`.
- `llm_service` - AI-сервис, доступен на `http://localhost:8001`.
- `ollama` - локальный сервер модели, доступен на `http://localhost:11434`.

Общая папка `./входные данные` монтируется:

- в `backend` как `/app/input` с правом записи;
- в `llm_service` как `/app/input` только для чтения.

Поэтому когда backend заменяет `MOL.xlsx`, файл обновляется на диске, а следующие запросы backend и AI-сервиса читают уже новую версию.

## Frontend

### `frontend/src/main.jsx`

Главный файл интерфейса. В нем находится компонент `App`.

Что делает:

- хранит состояние формы в `form`;
- загружает подсказки оборудования и сотрудников через `GET /api/suggestions`;
- показывает `datalist` для оборудования и сотрудников;
- при выборе оборудования заполняет:
  - наименование;
  - инвентарный номер;
  - количество;
  - ФИО сдающего;
  - должность сдающего;
- при выборе сотрудника заполняет ФИО и должность;
- загружает новый `MOL.xlsx` через `POST /api/upload-mol`;
- отправляет форму на генерацию PDF через `POST /api/generate-act`;
- отправляет вопрос AI-ассистенту через `POST /api/assistant`.

### `frontend/src/api.js`

Создает общий `axios`-клиент:

```js
baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000'
```

Все запросы frontend идут через этот клиент.

### `frontend/src/i18n.js`

Настраивает `i18next` для переводов/текстов интерфейса.

### `frontend/src/style.css`

Глобальные стили Tailwind CSS и дополнительные стили приложения.

### `frontend/package.json`

Скрипты и зависимости frontend:

- `npm run dev` - запуск Vite dev server;
- `npm run build` - production-сборка;
- `npm run preview` - предпросмотр сборки.

## Backend API

### `backend/backend/asgi.py`

Главная точка входа backend.

Здесь:

- инициализируется Django;
- создается FastAPI-приложение;
- подключается CORS;
- объявляются API-эндпоинты;
- Django-приложение монтируется в корень.

Эндпоинты:

- `GET /api/health` - проверка, что backend жив.
- `GET /api/suggestions?q=...&kind=...` - подсказки для оборудования и сотрудников.
- `POST /api/upload-mol` - загрузка нового `MOL.xlsx`.
- `POST /api/generate-act` - генерация PDF-акта.
- `POST /api/assistant` - прокси-запрос к `llm_service`.

### `backend/api/schemas.py`

Pydantic-схемы данных.

- `ActForm` - структура формы для генерации акта:
  - `name`;
  - `inventory_number`;
  - `unit`;
  - `quantity`;
  - `residual_price`;
  - `sender_name`;
  - `sender_position`;
  - `receiver_name`;
  - `receiver_position`;
  - `note`.
- `AssistantRequest` - тело запроса к AI-ассистенту с полем `query`.

### `backend/api/excel_service.py`

Вся основная логика чтения `MOL.xlsx` и поиска.

Файл `MOL.xlsx` ожидается двухлистовым:

Лист 1 - оборудование:

- A - ФИО сотрудника;
- B - инвентарный номер;
- C - наименование/характеристика;
- D - количество;
- E - остаточная цена.

Лист 2 - справочник сотрудников:

- A - ФИО сотрудника;
- B - должность.

Ключевые функции:

- `clean_text()` - чистит пробелы и пустые значения.
- `normalize()` - приводит значение к нормализованной строке для сравнения.
- `normalize_for_search()` - применяет нормализацию и словарь синонимов для поиска.
- `fuzzy_score()` - считает близость запроса к значению.
- `apply_fuzzy_filter()` - фильтрует DataFrame по нечеткому поиску.
- `_read_sheet()` - читает нужный лист Excel через pandas.
- `load_employee_directory()` - читает лист 2 и строит справочник сотрудников без дублей.
- `load_mol()` - читает лист 1, затем подставляет должности из листа 2 по ФИО.
- `find_residual_price()` - ищет остаточную цену по инвентарному номеру или наименованию.
- `records()` - возвращает строки `MOL.xlsx` в виде списка словарей.
- `suggestions()` - возвращает подсказки для frontend.
- `replace_mol()` - сохраняет загруженный пользователем `MOL.xlsx`, делает backup и валидирует новый файл.

Важная деталь: должность сотрудника берется из второго листа как из эталонного справочника. Первый лист отвечает за связь оборудования с сотрудником.

### `backend/api/document_service.py`

Генерация PDF.

Что происходит:

1. Backend копирует `входные данные/akt-template.xlsx` во временный output-файл.
2. Через `openpyxl` записывает значения формы в конкретные ячейки шаблона.
3. Если остаточная цена не пришла из frontend, backend ищет ее через `find_residual_price()`.
4. XLSX конвертируется в PDF через LibreOffice.
5. Готовый PDF возвращается пользователю.

Карта записи в шаблон:

- `C26` - наименование;
- `U26` - инвентарный номер;
- `AG26` - единица измерения;
- `AJ26` - количество;
- `AN26` - остаточная цена;
- `E33` - примечание;
- `D40` - должность сдающего;
- `U40` - ФИО сдающего;
- `D43` - должность принимающего;
- `U43` - ФИО принимающего.

Настройки ориентации/размера страницы в коде не применяются. PDF наследует параметры печати из самого `akt-template.xlsx`.

### `backend/backend/settings.py`

Настройки Django: секреты, debug, installed apps, middleware, templates, database и прочая базовая конфигурация Django-проекта.

### `backend/backend/urls.py`

URL-конфигурация Django. Основные прикладные API находятся не здесь, а в FastAPI-приложении внутри `asgi.py`.

### `backend/manage.py`

Стандартная Django-команда для административных задач.

## LLM service

### `llm_service/main.py`

Отдельное FastAPI-приложение для AI-ассистента.

Что делает:

- читает `MOL.xlsx`;
- фильтрует строки по запросу пользователя;
- готовит контекст в Markdown-таблице;
- отправляет промпт в Ollama;
- если модель недоступна, возвращает deterministic fallback-ответ из найденных строк.

Эндпоинты:

- `GET /health` - проверка сервиса и имя модели.
- `POST /answer` - ответ AI-ассистента.

Связь:

```text
frontend -> backend /api/assistant -> llm_service /answer -> ollama
```

Backend нужен как прокси, чтобы frontend общался только с основным API и не знал внутренний адрес `llm_service`.

## Файлы данных

### `входные данные/MOL.xlsx`

Главная база данных в Excel.

Используется:

- backend для подсказок, автозаполнения и поиска цены;
- llm_service для AI-ответов.

### `входные данные/MOL.backup.xlsx`

Backup предыдущей версии `MOL.xlsx`. Создается при загрузке нового файла, чтобы можно было восстановить старую базу при ошибке валидации.

### `входные данные/akt-template.xlsx`

Excel-шаблон акта. Backend не строит документ с нуля, а копирует этот файл и записывает значения в заданные ячейки. Печатные настройки PDF берутся из этого шаблона.

## Основные сценарии

### Поиск подсказок

```text
Пользователь вводит текст
  -> frontend вызывает GET /api/suggestions
  -> backend читает MOL.xlsx
  -> excel_service фильтрует строки
  -> frontend получает список datalist options
```

Для `kind=equipment` backend возвращает оборудование. Для `kind=employee` backend возвращает сотрудников из второго листа.

### Выбор оборудования

```text
Пользователь выбирает оборудование из datalist
  -> frontend находит выбранную запись в кеше equipment
  -> подставляет name, inventory_number, quantity
  -> подставляет sender_name из связи ОС -> сотрудник
  -> подставляет sender_position из справочника должностей
```

Связь ОС с сотрудником хранится на первом листе `MOL.xlsx`, а должность сотрудника подтягивается из второго листа.

### Загрузка нового MOL.xlsx

```text
Пользователь выбирает файл
  -> frontend отправляет POST /api/upload-mol
  -> backend сохраняет backup текущего MOL.xlsx
  -> backend записывает новый файл
  -> backend валидирует файл через load_mol()
  -> при ошибке возвращает backup обратно
```

После успешной загрузки frontend заново запрашивает подсказки.

### Генерация PDF

```text
Пользователь нажимает "Сформировать PDF"
  -> frontend отправляет POST /api/generate-act
  -> backend валидирует тело через ActForm
  -> document_service копирует akt-template.xlsx
  -> openpyxl записывает данные в ячейки
  -> LibreOffice конвертирует XLSX в PDF
  -> backend возвращает FileResponse
  -> frontend скачивает PDF
```

### AI-ассистент

```text
Пользователь задает вопрос
  -> frontend отправляет POST /api/assistant
  -> backend пересылает запрос в llm_service
  -> llm_service ищет релевантные строки в MOL.xlsx
  -> llm_service отправляет контекст в Ollama
  -> ответ возвращается на frontend
```

## Переменные окружения

### Backend

- `DJANGO_SECRET_KEY` - секрет Django.
- `DJANGO_DEBUG` - режим debug.
- `INPUT_DIR` - путь к папке входных Excel-файлов.
- `OUTPUT_DIR` - путь для временных XLSX/PDF.
- `LLM_SERVICE_URL` - адрес AI-сервиса.

### LLM service

- `INPUT_DIR` - путь к папке с `MOL.xlsx`.
- `OLLAMA_BASE_URL` - адрес Ollama.
- `OLLAMA_MODEL` - имя модели.

### Frontend

- `VITE_API_URL` - адрес backend API.

## Команды

Запуск всего проекта:

```bash
docker compose up --build
```

Загрузка модели после первого старта:

```bash
docker compose exec ollama ollama pull phi3.5
```

Локальная сборка frontend:

```bash
cd frontend
npm run build
```

Проверка Python-синтаксиса backend:

```bash
python3 -m compileall backend/api
```

