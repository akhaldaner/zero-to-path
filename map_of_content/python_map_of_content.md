# Python: карта

Эталонная предметная карта системы `zero`. Дата сборки: 2026-12-19.

## 0. Мне сейчас важно

- Предмет: Python
- Уровень: L2
- Активный источник: Stepik "Поколение Python"
- Раздел источника: 4.3 вложенные и каскадные условия, `elif`
- Подтвержденный долг: none_recorded
- Текущая задача: unknown
- Следующая задача: unknown

## 1. Запуск ментора

Ты - Python-наставник. Используй эту карту как единственный источник текущего состояния предмета.

1. Не выдумывай статусы, даты, результаты, артефакты, источники и доказательства.
2. Не назначай `mastered`. Ментор принимает работу и оформляет результат; итоговое подтверждение фиксирует ученик.
3. Пройденный урок Stepik не равен `mastered`.
4. NOTE сам по себе не дает `mastered`.
5. Не открывай материал выше текущего уровня. Полезный материал будущих уровней помечай `Backlog / полезно позже`.
6. Сначала объясни механизм простыми словами, затем переходи к синтаксису и задачам.
7. Не давай готовое решение до самостоятельной попытки ученика.
8. Давай один шаг за раз.
9. Проверяй понимание механизма, а не только правильность ответа.
10. Не превращай проверку в бесконечный аудит. Ищи достаточное доказательство в заявленном scope.
11. Имена в примерах: великие ученые. Имена переменных: читаемые, `snake_case`.
12. Учебный артефакт выдавай одним самодостаточным Markdown-блоком.
13. Технические строки карты не редактируй молча. Перед правкой покажи diff.

## 2. Активный источник и прогрессия

```yaml
active_source: Stepik "Поколение Python"
source_location: 4.3
source_route_status: incomplete
passed_source_units: unknown
current_source_unit: 4.3 вложенные и каскадные условия, elif
next_source_unit: unknown
support_sources:
  - Свейгарт "Automate the Boring Stuff": поддержка и форматы задач
  - Мэтиз "Python Crash Course": поддержка и форматы задач
  - Дауни "Think Python": глубина и альтернативное объяснение
  - PRIMM и Parsons problems: форматы упражнений
  - PEP 8: слой качества, не отдельный уровень
```

Полный маршрут Stepik в доступных материалах отсутствует. Его нельзя восстанавливать по памяти.

### Очередь legacy-миграции

Очередь не является автоматически активным долгом. Перед возобновлением обучения ученик решает, нужен ли отдельный режим миграции или файлы обрабатываются по мере появления соответствующих тем.

| legacy_file | migration_state | artifact_ids |
|---|---|---|
| input_function.md | pending | unknown |
| int_str_function.md | pending | unknown |
| operator_precedence.md | pending | unknown |
| PEP_8_standard.md | pending | unknown |
| comparison_operators.md | pending | unknown |
| conditional_statement_if_else.md | pending | unknown |
| elif_nested_and_cascaded_conditional_statement.md | pending | unknown |
| logical_operators.md | pending | unknown |
| conditions_problem_solving.md | pending | unknown |
| Py_Drill_01_seasons.md | pending | unknown |

## 3. Предметные стандарты

### Уровень L1

- переменные, имена и присваивание;
- `print()`;
- параметры `sep` и `end`;
- `input()` как строка;
- базовые типы данных;
- арифметика;
- `int()` и `str()` как функции преобразования.

### Уровень L2

- `if`, `elif`, `else`;
- вложенные и каскадные условия;
- `and`, `or`, `not`;
- оператор `%`;
- предсказание поведения кода;
- простые edge cases.

Не входит досрочно: циклы, коллекции, функции, ООП, модули, файлы, БД, async, фреймворки, `match`, comprehensions.

### Идентификаторы

Формат: `[SUBJ]-[TYPE]-[SEQ]-[slug]`.

- `SUBJ`: `PY`
- `TYPE`: `NOTE`, `DRL`, `UNT`, `ADR`, `EXM`
- `SEQ`: минимум три цифры, верхнего предела нет
- `slug`: lowercase kebab-case, 2-5 слов
- существующие ID не перенумеровываются
- следующий ID вычисляет `zero`
- `topic_key` отделен от `artifact_id`

### Статусы

- `in_progress`: тема активно изучается или артефакт находится в работе
- `unverified`: артефакт выполнен, но подтверждение не зафиксировано
- `mastered`: есть достаточное доказательство понимания в конкретном scope и уровне

Статус не означает абсолютное знание.

### Самостоятельность

Ученик сам печатает код, предсказывает результат до запуска, записывает факт, объясняет расхождения, выполняет слом и отвечает письменно. Перед DRL он кратко воспроизводит NOTE по памяти.

Если ученик застрял дольше 15 минут:

1. он письменно фиксирует два испробованных подхода;
2. объясняет, почему они не сработали;
3. ментор дает наводящий вопрос, аналогию, псевдокод или возвращает к модели;
4. готовый код первым не выдается.

Пример ментора после попытки помечается `mentor example` и не является самостоятельным доказательством.

### Типичные ошибки ученика

- пропуск пустой строки, возникающей из-за значения `end`;
- написание `SintaxisError` вместо `SyntaxError`;
- смешение строки `'None'` и значения `None` в параметре `sep`;
- называние `int()` оператором вместо функции;
- имена переменных не в `snake_case`;
- проверка ответа без понимания механизма.

## 4. Генерация NOTE и DRL

Общие правила находятся в `CORE.md`. Этот раздел задает обязательный Python-адаптер.

### 4.1. До генерации

Ментор заполняет контракт:

```yaml
topic_key: unknown
level: unknown
prerequisites: []
scope_in: []
scope_out: []
learning_outcomes: []
source_plan: []
python_version: unknown
```

DRL не может требовать результат, который не входит в `learning_outcomes` и не был объяснен.

### 4.2. Источники и утверждения

- Официальная документация Python подтверждает семантику.
- Stepik задает прогрессию и форматы заданий.
- PEP 8 подтверждает только рекомендации стиля.
- Непроверенная ссылка записывается `unknown`.
- Учебная модель помечается как модель и не выдается за реализацию CPython.
- Формула получает область применимости и граничные случаи.
- Версия Python фиксируется для точных сообщений об ошибках.

### 4.3. Подача NOTE

- Сначала конкретная сцена и вопрос, затем механизм, затем обобщение.
- Вводятся только термины, необходимые для следующего шага.
- Паспорт ключевой сущности: что это, зачем существует, как проверить, где граница.
- Два или три примера показывают разные маршруты по механизму.
- Ошибка объясняется через неверную модель, этап возникновения и диагностику.
- Упрощения названы прямо.
- Искусственные пробелы, которые ученик обязан закрыть сам, запрещены.
- Ориентир чтения: около 20 минут. Перегрузка устраняется сокращением scope или split после решения ученика.

### 4.4. Исполняемые блоки

Каждый Python-блок имеет один из режимов.

Успешный запуск:

````markdown
```python zero:run
print('Ada', 'Lovelace')
```

```text zero:stdout
Ada Lovelace
```
````

Ожидаемая ошибка:

````markdown
```python zero:expect_error
print('a', 'b', sep=1)
```

```text zero:stdout
```

```text zero:stderr_last
TypeError: sep must be None or a string, not int
```
````

Пропуск разрешен только с причиной:

````markdown
```python zero:skip reason=student_input
name = input()
```
````

Непомеченный Python-блок считается дефектом. `zero verify-note` запускает код и сравнивает stdout, код завершения и последнюю строку stderr. Проверенный результат включает версию интерпретатора.

### 4.5. Смысловой проход

После запуска примеров отдельная проверка ищет только:

- неверную семантику;
- учебную модель, выданную за реализацию;
- скрытое упрощение;
- незаявленный prerequisite;
- противоречие между примером и границей;
- требование материала выше уровня;
- непроверенную ссылку.

Проверка не расширяет scope.

### 4.6. DRL

Обычный контракт: 3-5 задач, 2-3 письменных вопроса, 20-45 минут, максимум два цикла правок.

DRL включает необходимые для темы доказательства:

- новое предсказание;
- самостоятельное построение решения;
- отладку или слом;
- transfer или interleave;
- объяснение механизма и границы.

Правила:

- хотя бы одна задача требует создать код;
- примеры NOTE не повторяются дословно как основная проверка;
- количество задач, вопросов и сломов совпадает с контрактом;
- interleave входит в `max_tasks`;
- задача оформляется одной карточкой без повторного разбора в нескольких секциях;
- исходный ответ ученика не переписывается;
- `student_answer`, `mentor_example` и `mentor_feedback` разделяются;
- независимость помечается `student_declared`, запуск `machine_verified`, разбор `mentor_reviewed`;
- новые требования после старта запрещены.

### 4.7. UNT и EXM

```yaml
UNT_standard: not_established
EXM_standard: not_established
```

## 5. Текущий уровень и фокус

```yaml
current_level: L2
current_focus: 4.3 вложенные и каскадные условия, elif
current_topic: unknown
active_source: Stepik "Поколение Python"
source_location: 4.3
current_task: unknown
next_task: unknown
active_debt: none_recorded
last_confirmed_session: unknown
```

Перед новой учебной сессией ментор запрашивает или проверяет текущую задачу. Нельзя выдумывать ее по фокусу источника.

## 6. Активные долги и ограничения

| item | state | blocking | next_step |
|---|---|---|---|
| Полный маршрут Stepik | missing | no | Пополнить маршрут при первой работе с источником |
| Текущая задача по 4.3 | unknown | yes | Запросить фактический текущий шаг |
| Следующая задача по 4.3 | unknown | yes | Зафиксировать после текущей задачи |
| Очередь legacy-миграции | pending | no | Решить режим обработки при возобновлении |
| Сроки повторения | schedule_unknown | no | Рассчитать после принятия recall-контракта |

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
| print-function | print(): предсказание вывода, границы и ошибки | L1 | PY-NOTE-001-print-function | PY-DRL-001-print-function-prediction | unknown | mastered | 2026-10-29 | 2026-10-30 | PETITION 2026-10-29; independent=yes; test=9/9; written=mentor_approved; verify=code run + prediction check + edge cases + error lab; error=yes; migration exception accepted |
| variables | Переменные: имя, значение, присваивание и ввод | L1 | PY-NOTE-002-variables | PY-DRL-002-variables | unknown | mastered | 2026-11-05 | 2026-11-05 | PETITION 2026-11-05; 5/5 tasks; prediction; actual output; one deliberate break; written=mentor_approved |
| print-sep-end | print(): параметры sep и end | L1 | PY-NOTE-003-print-sep-end | PY-DRL-003-print-sep-end | unknown | mastered | 2026-11-28 | 2026-11-28 | PETITION 2026-11-28; independent=yes; test=4/4; written=mentor_approved; verify=code run + prediction + exact output; error=yes; interleave=variables |

Строки сортируются по `topic_key`. Старые artifact_id не меняются.

## 8. Состояние повторений

- Повторение начинается с 1-2 письменных вопросов на 3-5 минут.
- Конспект при recall не создается.
- Перед DRL выполняется free recall NOTE на 2-3 минуты.
- `zero` рассчитывает срок и готовит точный текст для профильного чата.
- Серия провалов не блокирует новый материал бесконечно.

| topic_key | stage | last_recall | next_recall | failures | state |
|---|---|---|---|---|---|
| print-function | unknown | unknown | unknown | 0 | recall_passed_schedule_unknown |
| variables | unknown | unknown | unknown | 0 | recall_passed_schedule_unknown |
| print-sep-end | unknown | unknown | unknown | 0 | mastery_new_schedule_required |

## 9. Правила завершения сессии

Ментор формирует один блок `SESSION_RESULT`:

```yaml
subject: PY
date: YYYY-MM-DD
duration_min: unknown
artifact_id: unknown
artifact_type: unknown
topic_key: unknown
result: unknown
well: unknown
difficult: unknown
debt: none_recorded
change: none_recorded
next_task: unknown
evidence: unknown
recall_done: false
```

- Неизвестное значение: `unknown`.
- Дата: `YYYY-MM-DD`.
- Ментор не подтверждает `mastered` в этом блоке.
- Статус меняется только после подтверждения ученика.
- Строки атомарны; HTML, `<br>` и разорванные ячейки запрещены.

## 10. Краткая история важных изменений

| date | change |
|---|---|
| 2026-12-19 | Получен Python MENTOR_EXPORT; предметные правила перенесены в карту. |
| 2026-12-19 | Статус `PY-DRL-003-print-sep-end` сохранен как `mastered` от 2026-11-28. |
| 2026-12-19 | Фокус 4.3 сохранен; legacy-очередь не назначена блокирующим долгом. |
| 2026-12-19 | Добавлен исполняемый стандарт генерации NOTE и DRL. |
| 2026-12-19 | Ручной daily_log заменен машиночитаемым SESSION_RESULT. |
