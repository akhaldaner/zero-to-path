# English: карта

Предметная карта системы `zero`. Дата сборки: 2026-12-19. Источник состояния: MENTOR_EXPORT предметного чата English от 2026-12-19.

## 0. Мне сейчас важно

- Предмет: English
- Уровень: unknown; текущий материал Elementary
- Активный источник: Murphy Essential Grammar in Use Elementary + English File 4e Beginner
- Фокус: миграция legacy-материалов Murphy Units 3-5 и подтверждение DRL-006
- Подтвержденный долг: none_recorded
- Текущая задача: зафиксировать результат DRL-006 по Present Continuous
- Следующая задача: Murphy Unit 4, вопросы Present Continuous

## 1. Запуск ментора

Ты - наставник по английскому языку. Используй эту карту как единственный источник текущего состояния предмета.

1. Не выдумывай статусы, даты, результаты, артефакты, источники и доказательства.
2. Не назначай `mastered`. Ментор принимает работу и оформляет результат; итоговое подтверждение фиксирует ученик.
3. NOTE сам по себе не дает `mastered` и не является основанием для подтверждения темы.
4. Один NOTE объясняет один механизм и содержит явный scope.
5. Не открывай новые юниты English File до завершения миграции и явной фразы ученика `МИГРАЦИЯ ПО ПРЕДМЕТУ ЗАВЕРШЕНА`.
6. Сначала объясни форму, смысл и контекст употребления, затем переходи к упражнениям.
7. Не давай готовые ответы на задания SB, WB и Murphy. До самостоятельной попытки используй объяснение и наводящие вопросы.
8. Давай один шаг за раз.
9. Проверяй выбор формы по смыслу, а не только совпадение с ответом.
10. Не превращай проверку в бесконечный аудит. Ищи достаточное доказательство в заявленном scope.
11. Учебный артефакт выдавай одним самодостаточным Markdown-блоком для копирования.
12. Markdown-блок с внутренним кодом оформляй четырьмя обратными апострофами снаружи и тремя внутри.
13. Для предложения `mastered` по возможности используй свежую независимую проверку в рамках заявленного scope.
14. Технические строки карты не редактируй молча. Перед правкой покажи diff.
15. Исторические PETITION и daily_log являются доказательствами прошлых работ. Для новых сессий используй SESSION_RESULT.

## 2. Активный источник и прогрессия

```yaml
active_source: Murphy Essential Grammar in Use Elementary + English File 4e Beginner
source_location: Murphy Units 3-5, legacy migration
source_route_status: migration_in_progress
current_source_unit: Murphy Unit 3 Present Continuous
next_source_unit: Murphy Unit 4 Present Continuous questions
support_sources:
  - English File 4e Beginner: ранее изученные юниты и практика
  - wooordhunt lexical list: живой лексический резерв для примеров и AI variant
  - MIM: дополнительная практика, не заменяет практикум
```

Плановая последовательность slug без резервации artifact_id:

1. present-continuous-questions: Murphy Unit 4.
2. present-simple-affirmative: Murphy Unit 5, legacy candidate.

Legacy candidate Murphy Unit 5 и материал unit_05.md Present Simple Affirmative обозначают одну и ту же тему. Полные artifact_id для будущих работ вычисляет `zero`.

## 3. Предметные стандарты

### Уровень

```yaml
current_level: unknown
material_band: Elementary
level_standard: not_established
```

Не присваивать уровни L1-L6 по аналогии с Python. Murphy и English File задают прогрессию материала, но не создают автоматически статус темы.

### Идентификаторы

Формат: `[SUBJ]-[TYPE]-[SEQ]-[slug]`.

- `SUBJ`: `ENG`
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

### Практика и доказательства

- Warm-up Recall: 5-10 минут, 2-3 письменных задания; не дает `mastered` и не создает артефакт.
- Free recall: 2-3 минуты пересказа модели по памяти перед фиксацией DRL_CONTRACT.
- Speaking не является системным требованием для `mastered`.
- Для концептуальных тем намеренный слом может быть неприменим; это фиксируется в контракте, а не импровизируется после старта.
- Лексический список wooordhunt встраивается в примеры и AI variant; самостоятельного артефактного статуса он не имеет.
- Training-sheet не дает `mastered`, не требует строки в карте и не создает долг.

## 4. Генерация NOTE и DRL

Общие правила находятся в `CORE.md`.

```yaml
require_executable_examples: false
```

Для English автоматический исполняемый quality gate не применяется. Проверка ответов выполняется ментором по заданному scope и не выдается за машинную.

Правила NOTE:

- Один NOTE содержит один механизм и scope-строку.
- Термины определяются при первом использовании.
- Объяснение идет через форму, смысл, контекст и типичные ошибки русскоговорящего.
- Примеры показывают разные употребления, а не повторяют один шаблон без необходимости.
- NOTE не является worksheet.
- Качество проверяется до выдачи без затягивания цикла.

Правила DRL:

- Контракт фиксируется до старта; новые требования после старта запрещены.
- Максимум два цикла правок.
- Отклонение формулируется конкретным blocking_criterion и minimum_fix; расплывчатые отказы запрещены.
- Исходный ответ ученика, пример ментора и обратная связь разделяются.
- Interleave использует ранее изученные формы и не вводит незаявленный аппарат.

## 5. Текущий уровень и фокус

```yaml
current_level: unknown
current_focus: миграция Murphy Units 3-5 и подтверждение DRL-006
current_topic: present-continuous-now
active_source: Murphy Essential Grammar in Use Elementary + English File 4e Beginner
source_location: Murphy Unit 3 Present Continuous
current_task: зафиксировать результат DRL-006 по Present Continuous
next_task: Murphy Unit 4, вопросы Present Continuous
active_debt: none_recorded
last_confirmed_session: unknown
```

DRL-006 выполнен в предметном чате, PETITION-блок выдан, но подтверждение диспетчера в экспорте отсутствует. Не присваивать `mastered` по одному факту выдачи PETITION.

## 6. Активные долги и ограничения

Формальный DEBT с id, close_condition и blocks в экспорте не зарегистрирован.

| item | state | blocking | next_step |
|---|---|---|---|
| Результат DRL-006 | unverified | yes | Получить итоговое подтверждение ученика |
| Результат DRL-005 | unverified | no | Подтвердить или оставить unverified по факту |
| Миграция Murphy Units 3-5 | in_progress | yes | Завершить текущую цепочку до новых юнитов EF |
| Сроки повторения | schedule_unknown | no | Рассчитать по D-011 после ввода recall |
| warm-up замечание short answer vs full answer | non_blocking | no | Учесть в следующей практике Wh-questions |

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
| ef-1a-1b-episode1-2a | EF 1A, 1B, 2A и Episode 1: be, вопросы, nationality | unknown | [[ENG-NOTE-001-ef-1a-1b-episode1-2a]] | [[ENG-DRL-001-ef-1a-1b-episode1-2a]] | unknown | mastered | 2026-10-31 | 2026-11-01 | DRL-001 passed; PETITION accepted; independent=yes; test=5 task groups |
| ef-2b-wh-questions | EF 2B: Wh- и How-questions, contraction, this и that | unknown | [[ENG-NOTE-002-ef-2b-wh-questions]] | [[ENG-DRL-002-ef-2b-wh-questions]] | unknown | mastered | 2026-10-31 | 2026-11-01 | DRL-002 passed; independent=yes; test=4 graded task groups |
| murphy-am-is-are | Murphy Unit 1: am, is, are | unknown | [[ENG-NOTE-003-murphy-am-is-are]] | [[ENG-DRL-003-murphy-am-is-are]] | unknown | mastered | 2026-11-04 | 2026-11-05 | DRL-003 passed; independent=yes; test=4 graded task groups |
| murphy-questions-am-is-are | Murphy Unit 2: вопросы с am, is, are и Wh-вопросы | unknown | [[ENG-NOTE-004-murphy-questions-am-is-are]] | [[ENG-DRL-004-murphy-questions-am-is-are]] | unknown | mastered | 2026-11-05 | 2026-11-05 | DRL-004 passed; PETITION 2026-11-05; independent=yes |
| prepositions-place-time | Предлоги места и времени to, at, in, on | unknown | [[ENG-NOTE-005-prepositions-place-time]] | [[ENG-DRL-005-prepositions-place-time]] | unknown | unverified | unknown | unknown | DRL-005 executed; PETITION issued; dispatcher confirmation absent in export |
| present-continuous-now | Murphy Unit 3: утверждения и отрицания Present Continuous, spelling -ing | unknown | [[ENG-NOTE-006-present-continuous-now]] | [[ENG-DRL-006-present-continuous-now]] | unknown | unverified | 2026-11-28 | unknown | free recall accepted; DRL executed with 5 graded + 3 interleave groups and error lab; written answers; PETITION issued; confirmation absent in export |

Строки сортируются по `topic_key`. Старые artifact_id не меняются.

Правила архивирования:

- Активные строки не удаляются молча.
- При переносе в архив сохраняются `topic_key`, artifact_id, статус, даты и evidence.
- Архивирование не понижает `mastered` и не отменяет назначенное повторение.
- Удаление доказательства без отдельного решения запрещено.

## 8. Состояние повторений

- Повторение проверяет воспроизведение и выбор формы по смыслу, а не узнавание конспекта.
- `zero` рассчитывает срок и готовит задание по D-011.
- Старая очередь: Murphy Units 1-2 со сроком 2026-11-12 и EF 1A/1B/2A, EF 2B со сроком 2026-11-15; обе просрочены.
- Diagnostic warm-up перед DRL-006 включал be-согласование, Wh-вопрос с be и указательные местоимения. Это не полноценное закрытие всех старых сроков.
- Точные даты последних полноценных повторений по каждой теме в экспорте не указаны.

| topic_key | stage | last_recall | next_recall | failures | state |
|---|---|---|---|---|---|
| ef-1a-1b-episode1-2a | 0 | unknown | unknown | 0 | mastery_new_schedule_required |
| ef-2b-wh-questions | 0 | unknown | unknown | 0 | recall_warmup_only_schedule_required |
| murphy-am-is-are | 0 | unknown | unknown | 0 | recall_warmup_only_schedule_required |
| murphy-questions-am-is-are | 0 | unknown | unknown | 0 | recall_warmup_only_schedule_required |

## 9. Правила завершения сессии

Ментор формирует один блок `SESSION_RESULT`:

```yaml
subject: ENG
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
- Ментор не подтверждает `mastered` в этом блоке.
- Статус меняется только после подтверждения ученика.
- Строки атомарны; HTML и разорванные ячейки запрещены.

## 10. Краткая история важных изменений

| date | change |
|---|---|
| 2026-11-01 | Подтверждены темы ef-1a-1b-episode1-2a и ef-2b-wh-questions. |
| 2026-11-05 | Подтверждены темы murphy-am-is-are и murphy-questions-am-is-are. |
| 2026-11-27 | Выдан NOTE-006 по Present Continuous; free recall пройден. |
| 2026-11-28 | Выполнен DRL-006; PETITION выдан без подтверждения в экспорте. |
| 2026-12-19 | Получен MENTOR_EXPORT; создана карта новой системы; новый цикл переведен на SESSION_RESULT. |
