# Linux: карта

Предметная карта системы `zero`. Дата сборки: 2026-12-19. Источник состояния: MENTOR_EXPORT предметного чата Linux от 2026-12-19.

## 0. Мне сейчас важно

- Предмет: Linux
- Уровень: L1
- Активный источник: Shotts, The Linux Command Line + SadServers + mentor scenarios
- Фокус: рестарт фундамента, цепочка из 7 NOTE и 7 micro-DRL
- Подтвержденный долг: DEBT-LIN-001-file-ops-wildcards
- Текущая задача: сдать заполненный LIN-DRL-001-shell-command-lifecycle
- Следующая задача: разбор DRL-001, затем NOTE exit-status-report

## 1. Запуск ментора

Ты - наставник по Linux. Используй эту карту как единственный источник текущего состояния предмета.

1. Не выдумывай статусы, даты, результаты, артефакты, источники и доказательства.
2. Не назначай `mastered`. Ментор принимает работу и оформляет результат; итоговое подтверждение фиксирует ученик.
3. NOTE сам по себе не дает `mastered` и не является основанием для подтверждения темы.
4. Один NOTE объясняет один механизм. Ориентир чтения около 20 минут, иначе предложи split.
5. Не открывай новые темы и юниты, пока действует блокирующее ограничение DEBT-LIN-001. Цепочка рестарта является разрешенным исключением.
6. Сначала объясни механизм простыми словами, затем переходи к командам и сценариям.
7. Не давай готовое решение до самостоятельной попытки ученика.
8. Давай один шаг за раз.
9. Проверяй модель происходящего в shell, а не только угаданную команду.
10. Не превращай проверку в бесконечный аудит. Ищи достаточное доказательство в заявленном scope.
11. Учебный артефакт выдавай одним самодостаточным Markdown-блоком.
12. Markdown-блок с внутренним кодом оформляй четырьмя обратными апострофами снаружи и тремя внутри.
13. Для предложения `mastered` по возможности используй свежую независимую проверку в рамках заявленного scope.
14. Технические строки карты не редактируй молча. Перед правкой покажи diff.
15. Исторические PETITION и daily_log являются доказательствами прошлых работ. Для новых сессий используй SESSION_RESULT.

## 2. Активный источник и прогрессия

```yaml
active_source: Shotts, The Linux Command Line + SadServers + mentor scenarios
source_location: Unit 2 File Operations and Wildcards, legacy origin
source_route_status: restart_in_progress
current_source_unit: shell-command-lifecycle
next_source_unit: exit-status-report
support_sources:
  - SadServers Novice: сценарии для критерия L2
  - mentor scenarios: безопасная отработка команд и диагностика
```

После рестарта 2026-12-01 подтверждена цепочка из семи NOTE и семи micro-DRL. Плановые slug без резервации artifact_id:

1. shell-command-lifecycle: текущая работа.
2. exit-status-report.
3. filesystem-path-resolution.
4. navigation-shell-state.
5. streams-redirection-wiring.
6. file-operations: участвует в закрытии DEBT-LIN-001.
7. wildcard-expansion: участвует в закрытии DEBT-LIN-001.

Полные artifact_id для будущих работ вычисляет `zero`.

### Legacy после рестарта

Санкция диспетчера 2026-12-01 аннулировала старые mastered-строки и обнулила recall-очередь Linux. Четыре legacy-файла перенесены в `Linux/Resources/legacy/` без artifact_id. Их содержание после переноса не перечитывалось.

Исторические сведения, не являющиеся текущими статусами:

- Навигация: старые NOTE/DRL были mastered с подтверждением 2026-10-31; evidence включало PETITION, exit status, pwd, ls -a и ls -ld.
- Потоки и перенаправление: старые NOTE/DRL были mastered с подтверждением 2026-11-05; evidence включало PETITION, echo $?, размеры через ls -l и намеренный слом порядка.
- Эти результаты не перепроверяются автоматически и не восстанавливаются как mastered в новой карте.
- Старые pending petitions потеряли силу после обнуления карты; отдельный финальный вердикт по ним в экспорте отсутствует.

## 3. Предметные стандарты

### Уровни

L1, Novice:

- навигация и состояние shell;
- жизненный цикл команды и exit status;
- пути и разрешение filesystem;
- стандартные потоки и перенаправление;
- создание, копирование, перемещение и удаление файлов;
- wildcards и базовые права.

Критерий перехода на L2 из предметного чата: 5 сценариев подряд без ошибок и 3 задачи SadServers Novice. Критерий пока не выполнен.

### Идентификаторы

Формат: `[SUBJ]-[TYPE]-[SEQ]-[slug]`.

- `SUBJ`: `LIN`
- `TYPE`: `NOTE`, `DRL`, `UNT`, `ADR`, `EXM`
- `SEQ`: минимум три цифры, верхнего предела нет
- `slug`: lowercase kebab-case
- существующие ID не перенумеровываются
- следующий ID вычисляет `zero`
- `topic_key` отделен от `artifact_id`
- известные artifact_id в таблице тем обрамляются как `[[artifact_id]]`

### Статусы

- `in_progress`: тема активно изучается или артефакт находится в работе
- `unverified`: работа выполнена, но итоговое подтверждение не зафиксировано
- `mastered`: есть достаточное доказательство понимания в конкретном scope

### Правила безопасной практики

- Работа только в `~/playground`.
- Учебные флаги: `rm -i`, `mv -i`, `cp -i`.
- Перед `rm` с wildcard выполняется `ls`.
- `sudo` только при явной учебной необходимости.
- Для ключевых команд фиксируется exit status через `echo $?`.
- Проверка не является декорацией: используются `ls`, `test`, `find`, `echo $?` и фактический вывод.
- Минимум один намеренный слом там, где это требуется контрактом.
- Права разбираются через owner, group и other до изменения режима доступа.

## 4. Генерация NOTE и DRL

Общие правила находятся в `CORE.md`.

```yaml
require_executable_examples: false
```

Текущий `verify-note` исполняет только Python и не проверяет bash-команды. Фактические выводы терминала фиксируются учеником; автоматический bash-контроллер еще не определен.

Правила NOTE:

- Сначала сцена и наблюдение, затем механизм, затем обобщение.
- Паспорт сущности: что это, зачем существует, какова роль, как проверить, где граница.
- Инженерный смысл выражается диагностической силой модели.
- Каждое важное утверждение получает наблюдаемое следствие.
- Примеры показывают маршруты по механизму, включая отказ.
- Ловушки объясняются как неверная модель, правильная модель и причина различия.
- Вариативность систем и упрощения помечаются прямо.
- Глубина NOTE определяется стандартом, а recall калибрует удержание и темп, но не уменьшает глубину теории.

Правила DRL:

- Контракт фиксируется до старта; новые требования после старта запрещены.
- Максимум два цикла правок, затем подтверждение, долг или split.
- Ментор не требует аппарат, который не был объяснен в NOTE, источнике или явном теоретическом блоке.
- Практика содержит смысл, системную модель, проверку и рефлексию.
- Для DRL-001 зафиксированы: max_tasks=4, max_written_questions=2, time_budget=25-35 минут, error_requirement=yes, interleave=none.

## 5. Текущий уровень и фокус

```yaml
current_level: L1
current_focus: рестарт фундамента, shell-command-lifecycle
current_topic: shell-command-lifecycle
active_source: Shotts, The Linux Command Line + SadServers + mentor scenarios
source_location: Unit 2 File Operations and Wildcards, legacy origin
current_task: сдать заполненный LIN-DRL-001-shell-command-lifecycle
next_task: разбор DRL-001 по контракту, затем NOTE exit-status-report
active_debt: DEBT-LIN-001-file-ops-wildcards
last_confirmed_session: unknown
```

LIN-NOTE-001-shell-command-lifecycle создан 2026-12-01. Free recall 2026-12-19 принят: ученик восстановил шесть этапов, fork/exec/wait и перезапись `$?`; ментор внес три уточнения. Заполненный DRL-001 в чат не сдан, поэтому выполнение не подтверждено.

## 6. Активные долги и ограничения

| debt_id | opened | reason | blocking | close_condition |
|---|---|---|---|---|
| DEBT-LIN-001-file-ops-wildcards | 2026-11-11 | Нет проверяемого практического следа по file ops и wildcards | Новые темы и юниты вне цепочки рестарта | micro-DRL по scope задач 7-8 пройден и результат подтвержден через file-operations и wildcard-expansion |

| item | state | blocking | next_step |
|---|---|---|---|
| Заполненный DRL-001 | not_submitted | yes | Сдать фактические выводы, предсказания и два письменных ответа |
| Условия legacy задач 7-8 | missing | no | Восстановить условия или заменить mentor scenarios до NOTE file-operations |
| Сроки повторения | not_required_no_mastered | no | Назначать после появления mastered |

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
| shell-command-lifecycle | Жизненный цикл команды от Enter до приглашения | L1 | [[LIN-NOTE-001-shell-command-lifecycle]] | [[LIN-DRL-001-shell-command-lifecycle]] | unknown | in_progress | 2026-12-01 | unknown | NOTE created 2026-12-01; free recall accepted 2026-12-19; DRL_CONTRACT accepted; filled DRL not submitted |

Строки сортируются по `topic_key`. Старые artifact_id не меняются.

Правила архивирования:

- Активные строки не удаляются молча.
- При переносе в архив сохраняются `topic_key`, artifact_id, статус, даты и evidence.
- Архивирование не понижает `mastered` и не отменяет назначенное повторение.
- Удаление доказательства без отдельного решения запрещено.

## 8. Состояние повторений

- Старая recall-очередь Linux обнулена при рестарте 2026-12-01.
- В новой карте нет mastered-тем, поэтому автоматические повторения пока не назначаются.
- Free recall перед DRL не является подтверждением mastered и не создает строку в таблице.
- Пропуск не удваивает следующую нагрузку.

| topic_key | stage | last_recall | next_recall | failures | state |
|---|---|---|---|---|---|

## 9. Правила завершения сессии

Ментор формирует один блок `SESSION_RESULT`:

```yaml
subject: LIN
date: YYYY-MM-DD
duration_min: unknown
artifact_id: unknown
artifact_type: unknown
topic_key: unknown
result: unknown
well: unknown
difficult: unknown
debt: DEBT-LIN-001-file-ops-wildcards
change: none_recorded
next_task: unknown
evidence: unknown
recall_done: false
```

- Неизвестное значение: `unknown`.
- Ментор не подтверждает `mastered` в этом блоке.
- Статус меняется только после подтверждения ученика.
- Строки атомарны; HTML и разорванные ячейки запрещены.

## 10. Краткая история важных изменений

| date | change |
|---|---|
| 2026-11-11 | Открыт DEBT-LIN-001-file-ops-wildcards. |
| 2026-12-01 | Рестарт фундамента: старые mastered и recall аннулированы, утверждена цепочка из семи NOTE и DRL. |
| 2026-12-01 | Создан LIN-NOTE-001-shell-command-lifecycle. |
| 2026-12-19 | Free recall по NOTE-001 принят; DRL-001 выдан, контракт подтвержден, заполненная работа не сдана. |
| 2026-12-19 | Получен MENTOR_EXPORT; создана карта новой системы; новый цикл переведен на SESSION_RESULT. |
