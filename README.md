# ServiceDesk — учёт касс, ПК и оборудования

Django 5.2 + SQLite + django-simple-history. Сайт: `https://ebashim.pythonanywhere.com`.

## Структура данных

```
Клиент → Локация (магазин, адрес) → Отдел (мясо, овощи…) → Устройство
```

- **Справочники** (клиенты, локации, отделы, виды устройств, банки-эквайеры, пользователи) — только в `/admin/`.
- **Устройства и фото** — добавляют и меняют техники через сайт.
- **История**: каждое изменение устройства пишется построчно (кто, когда, поле: было → стало).
  Лента — `/history/`, по устройству — внизу его карточки. Изменения справочников видны в админке (кнопка «История»).
- **Клиент указывается у устройства**, а не у магазина: в одном магазине (С-24) могут стоять кассы ИП Никулин, Овощей и Мяса.
- **K-92XXX** — номер неизвестен или под вопросом, повторяться может. Поиск «XXX» покажет все такие.
- **Загрузка списком**: `python manage.py import_devices файл.csv` (проверка) → `--apply` (запись), `--wipe` — сначала удалить всё.
  Формат: `Клиент;Магазин;Отдел;Вид;Внутр. номер;Frontol;Заметки`. На PythonAnywhere: залить CSV через Files и выполнить в консоли.
- **Название устройства** по умолчанию «Вид Номер» («Касса K-0101»), можно переписать.
- **План помещения** (страница локации, вкладка «План»): отделы — цветные зоны, устройства — значки с номером,
  кабели — по полю «Подключено к» (Интернет → роутер → свитч → устройства). Наведение подсвечивает путь до роутера,
  клик открывает карточку с IP/AnyDesk. «Редактировать план»: перетаскивать отделы и устройства, менять размер зон
  и помещения. Перенос устройства в зону другого отдела меняет его отдел (пишется в историю).
  Новый отдел с плана может добавить только тот, у кого есть право «Can add отдел» (по умолчанию админ).
  Вкладка «Дерево сети» — та же сеть списком.
- **QR-наклейка**: в карточке устройства. Скан телефоном открывает карточку.
- **Внутренний номер** (K-0123 у ПК и касс, SC-045 у весов; префикс задаётся у вида устройства в админке).
  Ищется в любом написании: «к123», «K 0123», «K-123». Enter при точном совпадении сразу открывает карточку.
  При добавлении форма подсказывает следующий свободный номер.
- **Переместить**: смена клиента/магазина/отдела с комментарием, пишется в историю отдельной строкой.
- **В 200**: списание в утиль с причиной. Такие устройства скрыты из поиска и схемы сети (фильтр «Статус → 200» показывает их).

## Роли

| Кто | Что может |
|---|---|
| Админ (superuser) | всё, включая `/admin/` и удаление |
| Группа «Техники» | смотреть всё, добавлять и менять устройства, загружать фото. Удалять и менять справочники не могут |

Группа «Техники» создаётся и обновляется автоматически при `migrate`.
Чтобы добавить техника: `/admin/` → Пользователи → Добавить → логин и пароль → на следующей странице заполнить имя и
в «Группы» выбрать **Техники**. Галочку «Статус персонала» **не** ставить.

## Локальный запуск

```powershell
cd D:\Claude\Projects\servicedesk
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py createsuperuser
.\.venv\Scripts\python manage.py demo_data      # необязательно: демо-магазин
.\.venv\Scripts\python manage.py runserver
```

## Деплой на PythonAnywhere (бесплатный аккаунт `ebashim`)

Код живёт в GitHub. Каждый `git push` в `main` запускает GitHub Action, он дёргает `/deploy` на сайте,
сайт делает `git pull`, `migrate`, `collectstatic` и перезапускается (так же, как в Tiknik).

### Первая настройка (один раз)

1. **Bash-консоль на PythonAnywhere:**
   ```bash
   git clone https://github.com/givemeasigh89/servicedesk.git ~/servicedesk
   # для приватного репозитория: https://<TOKEN>@github.com/givemeasigh89/servicedesk.git
   cd ~/servicedesk
   mkvirtualenv --python=python3.13 servicedesk
   pip install -r requirements.txt
   python -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50))" > .env
   python -c "import secrets; print('DEPLOY_SECRET=' + secrets.token_urlsafe(32))" >> .env
   echo "DJANGO_DEBUG=0" >> .env
   echo "DJANGO_ALLOWED_HOSTS=ebashim.pythonanywhere.com" >> .env
   cat .env   # DEPLOY_SECRET понадобится на шаге 4
   ```
   **Перенести готовую базу:** вкладка **Files** → папка `/home/ebashim/servicedesk/` → **Upload a file** →
   свой локальный `db.sqlite3` (со всеми данными и пользователями). Потом в консоли:
   ```bash
   cd ~/servicedesk && workon servicedesk
   python manage.py migrate
   python manage.py collectstatic --noinput
   ```
2. **Web → Add a new web app** → Manual configuration → Python 3.13.
   - *Virtualenv*: `/home/ebashim/.virtualenvs/servicedesk`
   - *Source code*: `/home/ebashim/servicedesk`
   - *Static files*: `/static/` → `/home/ebashim/servicedesk/staticfiles`; `/media/` → `/home/ebashim/servicedesk/media`
   - *Force HTTPS*: включить.
3. **WSGI-файл** (ссылка на странице Web) заменить целиком на:
   ```python
   import os, sys
   path = "/home/ebashim/servicedesk"
   if path not in sys.path:
       sys.path.insert(0, path)
   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
   Затем **Reload**.
4. **GitHub → репозиторий → Settings → Secrets and variables → Actions → New repository secret**:
   имя `DEPLOY_SECRET`, значение из `.env` на PythonAnywhere.
5. Зайти на сайт под своей учёткой — данные те же, что локально.

### Обновление

Просто `git push` в `main`. Если что-то упало — лог во вкладке Actions на GitHub.
Если поменялся `requirements.txt` — один раз вручную: `workon servicedesk && pip install -r requirements.txt`.
`db.sqlite3`, `media/` и `.env` в git не попадают и при деплое не трогаются.

### Бэкап

Вся база — один файл `~/servicedesk/db.sqlite3`, фото — в `~/servicedesk/media/`. Скачивать через Files.
Бесплатный аккаунт: 512 МБ диска; фото при загрузке ужимаются до 1600px (~200–400 КБ).
Бесплатное веб-приложение нужно продлевать раз в 3 месяца кнопкой на вкладке Web.
