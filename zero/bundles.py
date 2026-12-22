"""Generation of one-time LLM launch bundles."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .maps import SUBJECT_MAPS, audit_repository
from .route import route_map_path, validate_route_map
from .route import route_map_path, validate_route_map

REPOSITORY_URL = "https://github.com/akhaldaner/zero-to-path"


def render_mentor_bundle(root: Path, subject: str) -> str:
    key = subject.lower()
    if key not in SUBJECT_MAPS:
        raise ValueError(f"unknown subject: {subject}")
    audit = audit_repository(root)
    if not audit.ok:
        raise ValueError("repository audit failed; bundle was not created")
    core_path = root / "CORE.md"
    map_path = root / "map_of_content" / SUBJECT_MAPS[key]
    core = core_path.read_text(encoding="utf-8")
    subject_map = map_path.read_text(encoding="utf-8")
    return f"""# MENTOR_BUNDLE

bundle_type: mentor
subject: {key}
generated: {date.today().isoformat()}
source_of_truth: repository
repository: {REPOSITORY_URL}

Ты получаешь MENTOR_BUNDLE для запуска предметного ментора. Действуй строго по CORE и предметной карте. Не выдумывай состояние, статусы и доказательства. Не полагайся на историю другого чата. В конце сессии сформируй SESSION_RESULT по правилам CORE.

Ссылка на репозиторий приведена только как дополнительная справка. Если она недоступна, используй только содержимое этого файла.

---

# CORE.md

{core.rstrip()}

---

# {map_path.name}

{subject_map.rstrip()}
"""


def create_mentor_bundle(
    root: Path, subject: str, output_dir: Path | None = None
) -> Path:
    # Текст собирается до создания файла, чтобы ошибка не оставляла пустышку.
    text = render_mentor_bundle(root, subject)
    destination_dir = output_dir or root / ".local"
    destination_dir.mkdir(parents=True, exist_ok=True)
    path = destination_dir / f"mentor-{subject.lower()}.md"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)
    return path


def render_route_bundle(root: Path) -> str:
    audit = audit_repository(root)
    if not audit.ok:
        raise ValueError("repository audit failed; route bundle was not created")
    for name in SUBJECT_MAPS.values():
        path = root / "map_of_content" / name
        if not path.is_file():
            raise ValueError(f"subject map is missing: {path}")
    report = validate_route_map(root)
    if not report.ok:
        raise ValueError("route audit failed; route bundle was not created")
    core = (root / "CORE.md").read_text(encoding="utf-8")
    route_path = route_map_path(root)
    route_text = route_path.read_text(encoding="utf-8")
    return f"""# ROUTE_BUNDLE

bundle_type: route_mentor
generated: {date.today().isoformat()}
source_of_truth: CORE.md and .local/route_map.md
repository: {REPOSITORY_URL}

Ты получаешь ROUTE_BUNDLE для запуска маршрутного ментора. Источник истины это полный CORE.md и полная ROUTE_MAP ниже. Не полагайся на историю другого чата и на память платформы.

Не рассчитывай расписание, recall, очереди и учебный бюджет: это делает zero. Не дублируй предметных менторов. Не назначай статусы и не меняй состояние без решения ученика.

Рекомендации должны соответствовать текущей фазе и текущему уровню. Карьерные этапы видны как рубежи, а не как преждевременные задания.

Ссылка на репозиторий приведена только как дополнительная справка. Если она недоступна, используй только содержимое этого файла.

---

# CORE.md

{core.rstrip()}

---

# .local/route_map.md

{route_text.rstrip()}
"""


def create_route_bundle(root: Path, output_dir: Path | None = None) -> Path:
    # Текст собирается до создания файла, чтобы невалидная карта не оставляла пустышку.
    text = render_route_bundle(root)
    destination_dir = output_dir or root / ".local"
    destination_dir.mkdir(parents=True, exist_ok=True)
    path = destination_dir / "route-mentor.md"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)
    return path


def render_route_bundle(root: Path) -> str:
    audit = audit_repository(root)
    if not audit.ok:
        raise ValueError("repository audit failed; route bundle was not created")
    for name in SUBJECT_MAPS.values():
        path = root / "map_of_content" / name
        if not path.is_file():
            raise ValueError(f"subject map is missing: {path}")
    report = validate_route_map(root)
    if not report.ok:
        raise ValueError("route audit failed; route bundle was not created")
    core = (root / "CORE.md").read_text(encoding="utf-8")
    route_path = route_map_path(root)
    route_text = route_path.read_text(encoding="utf-8")
    return f"""# ROUTE_BUNDLE

bundle_type: route_mentor
generated: {date.today().isoformat()}
source_of_truth: CORE.md and .local/route_map.md
repository: {REPOSITORY_URL}

Ты получаешь ROUTE_BUNDLE для запуска маршрутного ментора. Источник истины это полный CORE.md и полная ROUTE_MAP ниже. Не полагайся на историю другого чата и на память платформы.

Не рассчитывай расписание, recall, очереди и учебный бюджет: это делает zero. Не дублируй предметных менторов. Не назначай статусы и не меняй состояние без решения ученика.

Рекомендации должны соответствовать текущей фазе и текущему уровню. Карьерные этапы видны как рубежи, а не как преждевременные задания.

Ссылка на репозиторий приведена только как дополнительная справка. Если она недоступна, используй только содержимое этого файла.

---

# CORE.md

{core.rstrip()}

---

# .local/route_map.md

{route_text.rstrip()}
"""


def create_route_bundle(root: Path, output_dir: Path | None = None) -> Path:
    # Текст собирается до создания файла, чтобы невалидная карта не оставляла пустышку.
    text = render_route_bundle(root)
    destination_dir = output_dir or root / ".local"
    destination_dir.mkdir(parents=True, exist_ok=True)
    path = destination_dir / "route-mentor.md"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)
    return path
