"""Русские сообщения пользовательского интерфейса zero."""

from __future__ import annotations

START_COPY_INSTRUCTION = (
    "Скопируй в профильный чат все строки между верхней и нижней линией "
    "из четырех обратных апострофов. Сами линии копировать не нужно."
)
START_NEXT_STEP = (
    "Следующий шаг: вставь скопированный текст в чат предметного ментора. "
    "После занятия запускай python3 -m zero record и вставь результатные блоки одним текстом."
)

RECORD_PASTE_HINT = (
    "Вставь скопированный текст с результатами ментора, нажми Enter, "
    "затем нажми Ctrl+D для завершения ввода. Коды: 0 - готово или записано, "
    "1 - ошибка проверки, 2 - preview готов и ждет подтверждения через --write."
)
RECORD_WRITE_NEEDS_DRAFT = (
    "запись --write возможна только по проверенному черновику: "
    "сначала выполни record без --write, посмотри diff и передай --draft ID"
)
RECORD_NO_BLOCKS = "результатные блоки не найдены во вставленном тексте"
RECORD_MIXED_SUBJECTS = (
    "пакет содержит разные предметы: применяй пакеты отдельно для каждого предмета"
)
RECORD_MULTI_SESSION = "на одном предмете допустим не более одного SESSION_RESULT в пакете"
RECORD_DUPLICATE_TOPIC = "в пакете несколько результатов для одной темы повторения"
RECORD_MASTERY_UNSUPPORTED = (
    "MASTERY_RESULT не поддерживается сценарием record: используй отдельные команды "
    "preview-mastery и apply-mastery"
)
RECORD_SKIPPED_YAML_WARNING = (
    "часть yaml-блоков пропущена как нерезультатная: сверь число блоков с занятием"
)
RECORD_NO_CHANGES = "изменений нет, запись не требуется"
RECORD_INVALID_NEXT = (
    "Карта не изменена. Можно исправить файл черновика в VS Code и повторить preview: "
    "python3 -m zero record --draft {draft_id}"
)
RECORD_READY_NEXT = (
    "Карта не изменена. Для записи выполни: "
    "python3 -m zero record --draft {draft_id} --write"
)
RECORD_DONE_TEXT = "Черновик записан один раз. Повторная запись этого же черновика заблокирована."

RECORD_DUPLICATE_IMPORT = "результат уже записан ранее (защита от повторного импорта)"
RESTORE_WRITE_NEEDS_ENTRY = (
    "запись восстановления --write возможна только по явному --entry ID: "
    "сначала выполни python3 -m zero restore и выбери запись журнала"
)
RESTORE_INVALID_ENTRY_ID = "некорректный ID записи журнала (ожидается 12 символов hex): {entry_id}"
RESTORE_NO_ACTIVE_ENTRIES = "в журнале нет активных записей для восстановления"
RESTORE_ENTRY_NOT_FOUND = "запись журнала не найдена: {entry_id}"
RESTORE_ENTRY_ALREADY_REVERTED = "запись журнала уже откачена ранее: {entry_id}"
RESTORE_NOT_LATEST = (
    "откат выполняется строго в обратном порядке: сначала восстанови последнюю активную запись "
    "{latest_id}, затем {entry_id}"
)
RESTORE_MAP_CHANGED = (
    "карта изменилась после этой записи, автоматический откат небезопасен: {map_name}. "
    "Сверь diff с бэкапом вручную или восстанови из своего git-коммита карты"
)
RESTORE_BACKUP_MISSING = "файл резервной копии не найден или поврежден: {backup_path}"
