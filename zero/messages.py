"""Сообщения пользовательского интерфейса zero."""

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
RECORD_MULTI_SESSION = (
    "на одном предмете допустим не более одного SESSION_RESULT в пакете"
)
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
RECORD_DONE_TEXT = (
    "Черновик записан один раз. Повторная запись этого же черновика заблокирована."
)

RECORD_DUPLICATE_IMPORT = "результат уже записан ранее (защита от повторного импорта)"
RESTORE_WRITE_NEEDS_ENTRY = (
    "запись восстановления --write возможна только по явному --entry ID: "
    "сначала выполни python3 -m zero restore и выбери запись журнала"
)
RESTORE_INVALID_ENTRY_ID = (
    "некорректный ID записи журнала (ожидается 12 символов hex): {entry_id}"
)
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

# Сообщения меню и проверки системы (v1.1, веха 4)
MENU_TITLE = "Меню zero"
MENU_ROOT_LINE = "Рабочая папка с картами [root]: {root}"
MENU_OPTIONS = (
    "1. Начать занятие и получить терминальный блок для копирования ментору [python3 -m zero start]\n"
    "2. Записать результаты занятия [python3 -m zero record]\n"
    "3. Восстановить запись из журнала [python3 -m zero restore]\n"
    "4. Показать состояние предмета [python3 -m zero show]\n"
    "5. Показать план учебного окна [python3 -m zero plan]\n"
    "6. Подготовить текст ментора одним блоком для ручного копирования [python3 -m zero bundle mentor]\n"
    "7. Проверить систему [python3 -m zero doctor]\n"
    "0. Выход [также q, Ctrl+D или Ctrl+C]"
)
MENU_CHOICE_PROMPT = "Выбери пункт меню [0-7]: "
MENU_GOODBYE = "Выход из меню. Карты без твоего подтверждения не менялись."
MENU_EOF_EXIT = (
    "Ввод завершен [Ctrl+D или прерывание]. Выход из меню, запись не выполнялась."
)
MENU_INVALID_CHOICE = "Неизвестный пункт меню. Введи цифру от 0 до 7 или q для выхода."
MENU_SUBJECT_PROMPT = (
    "Предмет [PY, MATH, LIN, ENG, CS или полное название; Enter - автовыбор по плану]: "
)
MENU_MINUTES_PROMPT = "Время учебного окна в минутах [60]: "
MENU_RECALL_MINUTES_PROMPT = "Бюджет времени на recall в минутах [15]: "
MENU_DATE_PROMPT = "Дата окна ГГГГ-ММ-ДД [сегодня {today}]: "
MENU_RECORD_DRAFT_OR_PASTE = "Введи draft_id сохраненного черновика или нажми Enter для вставки нового текста результатов: "
MENU_RECORD_PASTE_HINT = (
    "Вставь блоки RECALL_RESULT и SESSION_RESULT по порядку. На отдельной строке "
    "напиши END и нажми Enter для завершения вставки:"
)
MENU_ALLOW_DUPLICATE_PROMPT = (
    "Похоже, эти результаты уже записаны [защита от повторного импорта]. Для "
    "осознанного повтора введи точно слово yes [любой другой символ - отмена]: "
)
MENU_CONFIRM_WRITE_PROMPT = (
    "Проверь diff выше. Для записи введи точно слово yes [любой другой ввод - отмена]: "
)
MENU_CONFIRM_RESTORE_PROMPT = "Проверь diff отката выше. Для отката введи точно слово yes [любой другой ввод - отмена]: "
MENU_RESTORE_ID_PROMPT = (
    "Введи ID записи журнала [12 символов hex] или 0 для возврата в меню: "
)
MENU_SUBJECT_FOR_SHOW_PROMPT = (
    "Предмет для показа состояния [PY, MATH, LIN, ENG, CS или название]: "
)
MENU_BUNDLE_SUBJECT_PROMPT = (
    "Для какого предмета подготовить ментор-бандл [PY, MATH, LIN, ENG, CS]: "
)
MENU_COPY_BUNDLE_HINT = (
    "Скопируй в новый чат ментора все строки между верхней и нижней линией из "
    "обратных апострофов [сами линии не копируй]. Файлы при этом не создаются, "
    "системный буфер обмена не используется."
)
MENU_BUNDLE_HEADER = "bundle_terminal: OK"
MENU_CANCELLED_NO_WRITE = "Отменено: запись не выполнялась, карты на диске не изменены."
MENU_NO_CHANGES_INFO = (
    "Изменений в карты нет: запись не выполнялась, журнал не пополнялся."
)
MENU_INVALID_PREVIEW_INFO = (
    "Запись не выполнялась: preview вернул ошибки проверки. Исправь текст результатов "
    "и повтори пункт меню."
)
MENU_INVALID_RESTORE_INFO = (
    "Откат не выполнялся: условия безопасного восстановления не выполнены. Смотри "
    "причину в строках error: выше."
)
MENU_POSITIVE_INT_ERROR = "ожидается целое число больше 0, получено: {raw}"
MENU_NONNEG_INT_ERROR = "ожидается целое число не меньше 0, получено: {raw}"
MENU_SUBJECT_UNKNOWN = (
    "неизвестный предмет: {raw} [допустимы коды PY, MATH, LIN, ENG, CS или названия "
    "python, math, linux, english, cs]"
)
MENU_BACK_HOME = "Возврат в главное меню."
MENU_ERROR_TITLE = "Пункт меню не выполнен из-за ошибки, но меню продолжает работу."
MENU_ERROR_WHAT = "что произошло: {error}"
MENU_ERROR_DATA = "изменились ли данные: {state}"
MENU_ERROR_DATA_READONLY = "запись в этом шаге не выполнялась, данные карт не менялись"
MENU_ERROR_DATA_WRITE = (
    "операции записи откатывают уже измененные карты при сбое; если в ошибке выше "
    "есть предупреждение о частичной записи, сверь бэкапы в .local/backups, иначе "
    "карты не менялись"
)
MENU_ERROR_NEXT = "что сделать дальше: {next_step}"
MENU_NEXT_DEFAULT = (
    "повтори шаг с корректными значениями или выбери пункт 7 [проверка системы]. "
    "Прямая команда CLI тоже продолжает работать."
)
MENU_NEXT_RESTORE = (
    "проверь ID в списке журнала и условия отката: откатывается только последняя "
    "активная запись, карта после нее не должна была правиться вручную"
)

DOCTOR_HEADER_PASS = "doctor: PASS"
DOCTOR_HEADER_FAIL = "doctor: FAIL"
DOCTOR_WRITE_LINE = "write_performed: false"
DOCTOR_CHECK_OK_MARK = "OK"
DOCTOR_CHECK_FAIL_MARK = "ОШИБКА"
DOCTOR_SUM_PYTHON = "Версия Python"
DOCTOR_PYTHON_OK = "используется Python {ver} [требуется 3.12 или новее]"
DOCTOR_PYTHON_FAIL = (
    "текущий Python {ver} старее 3.12 - запускай команду через python3.12 или новее"
)
DOCTOR_SUM_DOCS = "Основные документы"
DOCTOR_DOCS_OK = "на месте все 4 документа [README, CORE, DECISIONS, ROADMAP]"
DOCTOR_DOCS_MISSING = "документ отсутствует или не читается как файл: {names}. Сверь корень проекта и восстанови файл"
DOCTOR_SUM_MAPS = "Пять предметных карт"
DOCTOR_MAPS_OK = "все 5 карт на месте в map_of_content/"
DOCTOR_MAPS_MISSING = (
    "карта отсутствует: {names}. Проверь каталог map_of_content или параметр --root"
)
DOCTOR_SUM_AUDIT = "Целостность карт [audit]"
DOCTOR_AUDIT_OK = "audit PASS: проверено тем {topics}, ошибок целостности нет"
DOCTOR_AUDIT_CRASH = "проверка аудита остановилась из-за ошибки чтения: {error}. Проверь карты в редакторе"
DOCTOR_SUM_GITIGNORE = "Защита приватных файлов от git [.gitignore]"
DOCTOR_GITIGNORE_OK = (
    ".local/ указан в .gitignore - журнал, бэкапы и черновики не попадут в коммит"
)
DOCTOR_GITIGNORE_FAIL = (
    "в .gitignore нет правила /.local/ [или файл .gitignore отсутствует]. Добавь "
    "строку /.local/ в .gitignore через редактор, иначе журнал и бэкапы могут попасть "
    "в коммит"
)
DOCTOR_SUM_MODULES = "Файлы пакета zero"
DOCTOR_MODULES_OK = "ключевые модули пакета zero на месте"
DOCTOR_MODULES_MISSING = "в пакете zero отсутствует модуль: {names}. Переустанови или восстанови файлы репозитория"
DOCTOR_WARNINGS_LABEL = "warnings:"
DOCTOR_WARNING_LINE = "warning:"
DOCTOR_WARN_UNKNOWN = (
    "в карте {path} поле {key} пока unknown [предупреждение, не ошибка: уточни задачу "
    "с ментором при занятии]"
)
DOCTOR_WARN_OTHER = "предупреждение аудита [{path}]: {message}"
DOCTOR_AUDIT_MISSING_DOC = "обязательный документ отсутствует в корне проекта"
DOCTOR_AUDIT_MISSING_MAP = "обязательная карта предмета отсутствует в map_of_content"
DOCTOR_AUDIT_MISSING_KEY = "в разделе 5 карты отсутствует ключ состояния {key}"
DOCTOR_AUDIT_DUP_KEY = (
    "ключ состояния {key} встречается в карте повторно: примеры вне раздела 5 не "
    "должны выглядеть как строки состояния"
)
DOCTOR_AUDIT_BAD_ROW = "строка таблицы тем повреждена [не хватает ячеек |...|]"
DOCTOR_AUDIT_FORBIDDEN = "в карте найден запрещенный маркер старого формата: {value}"
DOCTOR_AUDIT_BR = "в строке таблицы карты стоит HTML-тег <br>"
DOCTOR_AUDIT_TOPIC_KEY = "некорректный topic_key [нужны строчные латинские буквы и дефисы, без повторов и пробелов]"
DOCTOR_AUDIT_DUP_TOPIC = "topic_key повторяется в таблице тем этой карты"
DOCTOR_AUDIT_STATUS = "недопустимый статус темы [{value}] - допустимы только in_progress, unverified, mastered"
DOCTOR_AUDIT_MASTERED_DATE = (
    "у темы mastered отсутствует подтвержденная дата confirmed_date"
)
DOCTOR_AUDIT_MASTERED_EV = (
    "у темы mastered отсутствует evidence [описание доказательства]"
)
DOCTOR_AUDIT_FIELD = (
    "ошибка в поле темы [{message}] - проверь формат ID артефакта или даты ГГГГ-ММ-ДД"
)
DOCTOR_AUDIT_OTHER = "ошибка аудита карты или документа: {message}"
DOCTOR_MORE_ISSUES = " [и еще проблем: {count}]"
DOCTOR_FOOTER_NEXT = (
    "Что сделать дальше: система готова. Запускай python3 -m zero для работы в меню "
    "или используй прямые команды CLI."
)
DOCTOR_FOOTER_FIX = (
    "Что сделать дальше: исправь в редакторе пункты, отмеченные словом ОШИБКА, и "
    "повтори проверку. При проверке ни один файл не менялся - это гарантирует "
    "write_performed: false. Подробный машинный список ошибок можно посмотреть "
    "командой python3 -m zero audit."
)
