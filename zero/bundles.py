"""Generation of one-time LLM launch bundles."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .maps import SUBJECT_MAPS, audit_repository

REPOSITORY_URL = "https://github.com/akhaldaners/zero-to-path"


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
    destination_dir = output_dir or root / ".local"
    destination_dir.mkdir(parents=True, exist_ok=True)
    path = destination_dir / f"mentor-{subject.lower()}.md"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(render_mentor_bundle(root, subject))
    return path
