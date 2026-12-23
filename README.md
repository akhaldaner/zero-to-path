# Zero to Path

Моя личная система самообразования для маршрута Python Backend -> C++ и системное программирование -> CUDA/GPU -> AI Infrastructure.

Система оптимизирована не для публичной методики, а для реального обучения с минимальной ручной бюрократией. Запуск ментора возможен в любой LLM: платформенная память и история конкретного чата не требуются.

## Принципы системы

- Сначала объяснение и понимание механизма, затем проверка. Выполнение задачи само по себе не считается пониманием.
- Работа идет малыми и равномерными шагами. После пропуска нагрузка не удваивается.
- Сон, спорт и отдых являются частью плана и ограничивают учебную нагрузку.
- `mastered` означает достаточное доказательство в конкретном scope и уровне, а не абсолютное знание.
- Система служит обучению, а документы работают как вторая память, а не как самоцель.

## Источники истины

- [CORE.md](CORE.md): общие правила обучения, артефактов, проверок и взаимодействия с ИИ.
- `map_of_content/`: пять предметных карт со состоянием, стандартами, повторениями и лаунчерами менторов.
- [DECISIONS.md](DECISIONS.md): принятые архитектурные решения, включая D-011 о recall, D-014 о маршрутном менторе и D-015 о решении `mastered`.
- [ROADMAP.md](ROADMAP.md): рабочий план, критерии приемки и открытые вопросы.

Отдельный ручной файл оперативного состояния не ведется. Карты предметов являются каноническими источниками состояния. Слепки для LLM собираются из них программой `zero`. Состояние маршрута хранится в локальной `.local/route_map.md`, которая не коммитится.

## Структура

```text
zero-to-path/
├── CORE.md
├── DECISIONS.md
├── README.md
├── ROADMAP.md
├── map_of_content/
│   ├── python_map_of_content.md
│   ├── math_map_of_content.md
│   ├── linux_map_of_content.md
│   ├── english_map_of_content.md
│   └── cs_map_of_content.md
├── zero/
│   ├── bundles.py
│   ├── cli.py
│   ├── generation.py
│   ├── maps.py
│   ├── mastery.py
│   ├── messages.py
│   ├── plan.py
│   ├── recall.py
│   ├── recall_io.py
│   ├── route.py
│   ├── session.py
│   ├── verification.py
│   └── workflows.py
└── tests/
```

Личные дневники, фактические данные сна и нагрузки, локальные расписания и другие приватные данные не входят в публичную структуру.

## Быстрый запуск

Требуется Python 3.12 или новее. Внешние зависимости не нужны. Команды запускаются из корня репозитория.

Проверка целостности и текущего состояния:

```bash
python3 -m zero audit
python3 -m zero show python
python3 -m zero show math
```

`show` принимает полное название: `python`, `math`, `linux`, `english` или `cs`.

### План одного учебного окна

```bash
python3 -m zero plan --minutes 30
python3 -m zero plan --minutes 30 --recall-minutes 10 --subject PY
python3 -m zero plan --minutes 30 --date 2026-12-20
```

`--minutes` задает общее время окна. `--recall-minutes` ограничивает время recall и по умолчанию равен 10 минутам. Эффективный бюджет recall не больше общего времени. Одна recall-тема занимает слот в 5 минут.

Без `--subject` предмет выбирается по самой старой `last_confirmed_session`, где `unknown` считается самым старым значением. При равенстве учитывается самое раннее due-повторение, затем детерминированный порядок предметов. Код предмета для `--subject`: `PY`, `MATH`, `LIN`, `ENG` или `CS`, регистр не важен.

Команда показывает состояние выбранного предмета, recall-очередь, оставшееся время основной работы и текст после `mentor_text:` для копирования в профильный чат. Дополнительно в полях `upcoming_recall_total` и `upcoming_recall` показываются до пяти ближайших будущих сроков повторений выбранного предмета. Они справочные: в recall-очередь текущего окна не попадают и бюджет времени не уменьшают. Команда только читает карты. Пропуск окна ничего не записывает и не создает долг.

### Начало занятия одним сценарием

```bash
python3 -m zero start --minutes 30
python3 -m zero start --minutes 30 --recall-minutes 10 --subject PY --date 2026-12-20
```

`start` использует то же ядро расчета, что и `plan`, принимает те же флаги `--minutes`, `--recall-minutes`, `--subject` и `--date` и тоже только читает карты. Вместо сырого текста после `mentor_text:` команда выводит готовый к копированию блок между двумя линиями из четырех обратных апострофов.

Для переноса в чат ментора скопируй содержимое между этими линиями без самих линий. Внутри блока ментор получает инструкцию вернуть каждый `RECALL_RESULT` со строкой-меткой `RECALL_RESULT` и одним блоком `yaml`, а итог основного окна - со строкой-меткой `SESSION_RESULT` и одним полным блоком `yaml` по контракту сессии. Будущие сроки в текст для ментора не передаются, чтобы ментор не начинал повторение раньше срока.

После занятия результатовые блоки пока сохраняются по отдельным файлам и применяются существующими командами `preview-recall`, `apply-recall`, `preview-session` и `apply-session`. Общая запись нескольких блоков из одного текста относится к следующим этапам v1.1 и здесь не заявляется как готовая.

### Предметная работа и SESSION_RESULT

Следующий свободный ID и заготовка NOTE:

```bash
python3 -m zero next-id PY NOTE
python3 -m zero new-note PY input-returns-str --level L2
```

Проверка NOTE с учетом политики предметной карты:

```bash
python3 -m zero verify-note /absolute/path/to/note.md
```

Проверка и запись результата занятия:

```bash
python3 -m zero validate-session /absolute/path/to/session.md
python3 -m zero preview-session /absolute/path/to/session.md
python3 -m zero apply-session /absolute/path/to/session.md
python3 -m zero apply-session /absolute/path/to/session.md --write
```

`apply-session` без `--write` только показывает diff, не записывает и возвращает код 2 для валидного результата. Дальнейшие изменения видны в этом diff до явного разрешения записи.

С `--write` применяется точное, чувствительное к регистру правило `result`:

- при `result: completed` в `current_task` переносится `next_task` из `SESSION_RESULT`, а в карте `next_task` становится `unknown`; заодно обновляются `active_debt` и `last_confirmed_session`;
- при любом другом значении `result` `current_task` не меняется, а новый `next_task` из `SESSION_RESULT` записывается в `next_task`; также обновляются `active_debt` и `last_confirmed_session`.

`Completed` и другие написания с отличающимся регистром не считаются `completed`. Значения читаются и изменяются только в каноническом разделе `Текущий уровень и фокус`, не в примерах `SESSION_RESULT`. Отсутствие любого обрабатываемого для данного результата поля дает ошибку без частичного diff и без записи. Для `last_confirmed_session` всегда берется `date` из результата. Строки тем, `status`, evidence, `confirmed_date`, таблица повторений и `mastered` этой командой не меняются.

### Решение о mastered и MASTERY_RESULT

Проверка и запись отдельного заключения предметного ментора:

```bash
python3 -m zero validate-mastery /absolute/path/to/mastery-result.md
python3 -m zero preview-mastery /absolute/path/to/mastery-result.md
python3 -m zero apply-mastery /absolute/path/to/mastery-result.md
python3 -m zero apply-mastery /absolute/path/to/mastery-result.md --write
```

`apply-mastery` без `--write` только показывает diff. Для валидного положительного результата он возвращает код 2 и требует явного подтверждения записи. Для валидного `not_yet` изменений нет и подтверждение записи не требуется.

`SESSION_RESULT` и `RECALL_RESULT` не присваивают `mastered`. Положительная запись допускается только при `decision: mastered`, успешной независимой проверке, успешном письменном объяснении и конкретных прямых доказательствах. Программа меняет только `status`, `confirmed_date` и `evidence` одной строки темы, сохраняя прежнее evidence. Таблица повторений этим результатом не изменяется. При `not_yet` или failed проверке карта не меняется.

Повторное подтверждение уже существующего `mastered`, понижение статуса и отмена старого решения пока не реализованы. Полный контракт находится в `CORE.md` и D-015.

### Повторения

Очередь с общим бюджетом времени:

```bash
python3 -m zero recall --budget-min 10
python3 -m zero recall --budget-min 10 --subject PY --date 2026-12-20
```

Проверка и применение `RECALL_RESULT`:

```bash
python3 -m zero preview-recall /absolute/path/to/recall-result.md
python3 -m zero apply-recall /absolute/path/to/recall-result.md
python3 -m zero apply-recall /absolute/path/to/recall-result.md --write
```

`apply-recall` меняет только поля recall в строке соответствующей темы. `last_recall` записывается при фактическом `pass` или `fail`, но не при `skip`. Подробные правила находятся в `CORE.md` и D-011.

### Mentor bundle

```bash
python3 -m zero bundle mentor python
python3 -m zero bundle mentor math
```

Bundle создается в `.local/mentor-<subject>.md` из актуального `CORE.md` и предметной карты. Существующий файл автоматически не перезаписывается.

### Маршрутный ментор

Локальная карта маршрута создается один раз:

```bash
python3 -m zero route init
```

Проверка карты, текущая фаза и полный трекер:

```bash
python3 -m zero route audit
python3 -m zero route show
python3 -m zero route tracker
```

`route tracker` показывает все фазы, учебные блоки и карьерные рубежи. Это проекция ROUTE_MAP: расписание, recall и учебный бюджет она не рассчитывает, готовность к рубежам не вычисляет.

Route bundle для запуска маршрутного ментора в любом чате:

```bash
python3 -m zero bundle route
```

Создается `.local/route-mentor.md` из полного `CORE.md` и полной актуальной ROUTE_MAP. При невалидной карте файл не создается, существующий bundle не перезаписывается.

Тесты:

```bash
python3 -m unittest discover -s tests -v
```

## Рабочий цикл

1. `zero plan` выбирает окно по сохраненным данным и бюджету времени.
2. Ученик передает `mentor_text` в профильный чат. Ментор проводит recall и основную работу, но не присваивает `mastered`.
3. По фактическим результатам ментор формирует отдельные `RECALL_RESULT` и, если было основное окно, один `SESSION_RESULT`.
4. Ученик проверяет блоки глазами, запускает проверку и preview, затем явно разрешает запись с `--write`.
5. Следующий `zero plan` использует обновленные карты. Если занятие не состоялось, команда ничего не меняет.

Функции отмечаются готовыми только после автоматических тестов и соответствующих проверок. Текущие этапы находятся в [ROADMAP.md](ROADMAP.md).
