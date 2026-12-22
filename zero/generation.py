"""Creation of learning artifact drafts."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import sys

from .maps import next_artifact_id


def render_note(artifact_id: str, topic_key: str, level: str) -> str:
    return f"""# {artifact_id}

artifact_id: {artifact_id}
artifact_type: NOTE
topic_key: {topic_key}
level: {level}
status: draft
date: {date.today().isoformat()}
python_version: {sys.version.split()[0]}
verification_status: pending

## Контракт

prerequisites: []
scope_in: []
scope_out: []
learning_outcomes: []
source_plan: []

## Сцена и вопрос

TODO: конкретная ситуация, из которой возникает потребность в механизме.

## Модель

TODO: сначала наблюдение, затем механизм, затем компактное обобщение.

## Примеры

TODO: примеры разных маршрутов по механизму. Каждый Python-блок пометить zero:run, zero:expect_error или zero:skip reason=...

## Границы и упрощения

TODO: область применимости, граничные случаи и явные упрощения.

## Ошибки и диагностика

TODO: неверная модель, этап ошибки, наблюдаемый симптом и исправление.

## Самопроверка

- [ ] Я могу объяснить механизм без конспекта.
- [ ] Я могу предсказать результат нового примера.
- [ ] Я могу назвать границу модели.

## Источники

TODO: первичная документация для семантики, курс для прогрессии, PEP 8 только для стиля.
"""


def create_note(
    root: Path, subject: str, slug: str, level: str, output_dir: Path | None = None
) -> Path:
    subject = subject.upper()
    if not re.fullmatch(r"[A-Z]{2,5}", subject):
        raise ValueError("subject must contain 2-5 Latin letters")
    if not re.fullmatch(r"L[1-9]\d*", level):
        raise ValueError("level must look like L1, L2, L3")
    artifact_id = next_artifact_id(root, subject, "NOTE", slug)
    destination = output_dir if output_dir is not None else Path("artifacts") / subject
    if not destination.is_absolute():
        destination = root / destination
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"{artifact_id}.md"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(render_note(artifact_id, slug, level))
    return path
