"""Локальный маршрут: канонический .local/route_map.md, проверка и проекции.

Модуль не рассчитывает расписание, recall, очереди и учебный бюджет.
Предметные состояния для построения трекера не читаются.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import re

from .maps import SUBJECT_MAPS, audit_repository

ROUTE_RELATIVE = Path(".local") / "route_map.md"
CURRENT_SECTION = "Текущий маршрут"
PHASES_SECTION = "Фазы маршрута"
BLOCKS_SECTION = "Учебные блоки"
MILESTONES_SECTION = "Карьерные рубежи"
MARKET_SECTION = "Рыночные наблюдения"
DECISIONS_SECTION = "Решения и изменения"
SECTION_NAMES = (
    CURRENT_SECTION,
    PHASES_SECTION,
    BLOCKS_SECTION,
    MILESTONES_SECTION,
    MARKET_SECTION,
    DECISIONS_SECTION,
)
CURRENT_KEYS = (
    "route_version",
    "current_phase",
    "career_readiness",
    "next_phase_gate",
    "target_role",
    "contact_cadence",
    "last_route_review",
    "next_route_review",
)
PHASE_HEADER = ("phase_key", "title", "order", "status", "exit_criteria", "evidence")
BLOCK_HEADER = (
    "block_key",
    "title",
    "phase_key",
    "subject_code",
    "order",
    "status",
    "next_gate",
    "evidence",
)
MILESTONE_HEADER = (
    "milestone_key",
    "title",
    "phase_key",
    "status",
    "target_date",
    "criteria",
    "evidence",
)
MARKET_HEADER = (
    "observed_at",
    "source",
    "region",
    "target_role",
    "observation",
    "decision",
)
DECISION_HEADER = ("decided_at", "source", "topic", "proposal", "decision", "reason")
STATUSES = {"not_started", "in_progress", "blocked", "gate_review", "completed"}
CADENCES = {"monthly", "biweekly", "weekly"}
ALLOWED_SUBJECT_CODES = {"PY", "MATH", "LIN", "ENG", "CS", "CPP", "CUDA", "AI", "none"}
MARKET_DECISIONS = {"pending", "accepted", "rejected"}
DECISION_SOURCES = {"student", "route_mentor", "market"}
DECISION_VALUES = {"accepted", "rejected"}
KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CURRENT_LINE_RE = re.compile(r"([a-z_]+):[ \t]*(.*?)[ \t]*")


@dataclass
class RouteAuditReport:
    issues: list[str] = field(default_factory=list)
    phase_count: int = 0
    block_count: int = 0
    milestone_count: int = 0
    market_count: int = 0
    decision_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.issues


@dataclass
class RouteMap:
    current: dict[str, str] = field(default_factory=dict)
    phases: list[dict[str, str]] = field(default_factory=list)
    blocks: list[dict[str, str]] = field(default_factory=list)
    milestones: list[dict[str, str]] = field(default_factory=list)
    market: list[dict[str, str]] = field(default_factory=list)
    decisions: list[dict[str, str]] = field(default_factory=list)


def route_map_path(root: Path) -> Path:
    return root / ROUTE_RELATIVE


def _is_canonical_date(value: str) -> bool:
    # fromisoformat принимает и неканонические записи, поэтому сверяем обратно.
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _heading_pattern(name: str) -> re.Pattern[str]:
    # Каноническим считается только точный заголовок второго уровня.
    return re.compile(rf"^##[ \t]+{re.escape(name)}[ \t]*$", re.MULTILINE)


def _section_pattern(name: str) -> re.Pattern[str]:
    return re.compile(
        rf"^##[ \t]+{re.escape(name)}[ \t]*\n(?P<body>.*?)(?=^##[ \t]|\Z)",
        re.MULTILINE | re.DOTALL,
    )


def _order_of(row: dict[str, str]) -> int | None:
    text = row.get("order", "")
    if not text.isdigit() or int(text) <= 0:
        return None
    return int(text)


def _parse_current(body: str, report: RouteAuditReport) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = CURRENT_LINE_RE.fullmatch(line)
        if not match:
            report.issues.append(f"{CURRENT_SECTION}: invalid line: {line}")
            continue
        key, value = match.groups()
        if key in values:
            report.issues.append(f"{CURRENT_SECTION}: duplicate key: {key}")
            continue
        if key not in CURRENT_KEYS:
            report.issues.append(f"{CURRENT_SECTION}: unknown key: {key}")
            continue
        values[key] = value
    for key in CURRENT_KEYS:
        if key not in values:
            report.issues.append(f"{CURRENT_SECTION}: missing key: {key}")
    return values


def _parse_table(
    body: str, header: tuple[str, ...], name: str, report: RouteAuditReport
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header_seen = False
    separator_seen = False
    rows_since_header = 0
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        if "<br>" in line:
            report.issues.append(f"{name}: HTML break in table row")
            continue
        cells = _split_row(line)
        is_separator = all(re.fullmatch(r"\s*-{3,}\s*", cell) for cell in cells)
        if cells == list(header):
            if header_seen:
                report.issues.append(f"{name}: duplicate table header")
            header_seen = True
            separator_seen = False
            rows_since_header = 0
            continue
        if is_separator:
            if not header_seen or separator_seen or rows_since_header:
                report.issues.append(f"{name}: separator outside header")
            separator_seen = True
            continue
        if not header_seen:
            report.issues.append(f"{name}: row before header")
            continue
        if len(cells) != len(header):
            report.issues.append(f"{name}: malformed table row")
            continue
        rows.append(dict(zip(header, cells, strict=True)))
        rows_since_header += 1
    if not header_seen:
        report.issues.append(f"{name}: table header is missing")
    return rows


DEFAULT_ROUTE_MAP = """# ROUTE_MAP

## Текущий маршрут

route_version: 1
current_phase: foundation
career_readiness: foundation
next_phase_gate: python-backend-readiness
target_role: Python Backend Developer
contact_cadence: monthly
last_route_review: unknown
next_route_review: unknown

## Фазы маршрута

| phase_key | title | order | status | exit_criteria | evidence |
|---|---|---|---|---|---|
| foundation | Создание базы | 1 | in_progress | базовые предметы подтверждены в заявленных scope и текущие долги не блокируют продвижение | unknown |
| python-backend-readiness | Готовность Python Backend | 2 | not_started | прикладной backend-проект работает и независимо разобран; целевая роль покрыта проверяемыми доказательствами | unknown |
| first-python-backend-job | Первая работа Python Backend | 3 | not_started | получено и подтверждено реальное предложение о работе | unknown |
| cpp-systems | C++ и системное программирование | 4 | not_started | C++ и системная база подтверждены переносом и удержанием | unknown |
| cuda-gpu | CUDA/GPU | 5 | not_started | CUDA/GPU база подтверждена переносом и удержанием | unknown |
| ai-infrastructure | AI Infrastructure | 6 | not_started | целевые рубежи AI Infrastructure подтверждены переносом и удержанием | unknown |

## Учебные блоки

| block_key | title | phase_key | subject_code | order | status | next_gate | evidence |
|---|---|---|---|---|---|---|---|
| python-core | Python | foundation | PY | 1 | in_progress | устойчивая опора по текущему предметному scope | unknown |
| math-core | Math | foundation | MATH | 2 | in_progress | устойчивая опора по текущему предметному scope | unknown |
| linux-core | Linux | foundation | LIN | 3 | in_progress | устойчивая опора по текущему предметному scope | unknown |
| english-core | English | foundation | ENG | 4 | in_progress | устойчивая опора по текущему предметному scope | unknown |
| cs-core | Computer Science | foundation | CS | 5 | in_progress | устойчивая опора по текущему предметному scope | unknown |
| cpp-systems-core | C++ и системное программирование | cpp-systems | CPP | 6 | not_started | системная база C++ и контроль ресурсов | unknown |
| cuda-gpu-core | CUDA/GPU | cuda-gpu | CUDA | 7 | not_started | вычисления на GPU и модель памяти | unknown |
| ai-infrastructure-core | AI Infrastructure | ai-infrastructure | AI | 8 | not_started | инфраструктурные рубежи целевого маршрута | unknown |

## Карьерные рубежи

| milestone_key | title | phase_key | status | target_date | criteria | evidence |
|---|---|---|---|---|---|---|
| python-backend-portfolio | Портфолио Python Backend | python-backend-readiness | not_started | unknown | прикладной backend-проект выполняет заявленную задачу и разобран независимо | unknown |
| python-backend-interview-readiness | Готовность к собеседованиям Python Backend | python-backend-readiness | not_started | unknown | покрыты целевые темы, проект и ответы по нему подтверждены проверками | unknown |
| first-python-backend-job | Первая работа Python Backend | first-python-backend-job | not_started | unknown | получено и подтверждено реальное предложение о работе | unknown |

## Рыночные наблюдения

| observed_at | source | region | target_role | observation | decision |
|---|---|---|---|---|---|

## Решения и изменения

| decided_at | source | topic | proposal | decision | reason |
|---|---|---|---|---|---|
"""


def create_default_route_map(root: Path) -> Path:
    for name in SUBJECT_MAPS.values():
        path = root / "map_of_content" / name
        if not path.is_file():
            raise ValueError(f"subject map is missing: {path}")
    audit = audit_repository(root)
    if not audit.ok:
        raise ValueError("repository audit failed; route map was not created")
    path = route_map_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(DEFAULT_ROUTE_MAP)
    return path


def _check_current(values: dict[str, str], report: RouteAuditReport) -> None:
    if any(key not in values for key in CURRENT_KEYS):
        return
    if values["route_version"] != "1":
        report.issues.append("route_version must be 1")
    for key in ("current_phase", "career_readiness", "next_phase_gate"):
        if not values[key]:
            report.issues.append(f"{CURRENT_SECTION}: empty value: {key}")
    if values["contact_cadence"] not in CADENCES:
        report.issues.append("contact_cadence must be monthly, biweekly or weekly")
    for key in ("last_route_review", "next_route_review"):
        if values[key] != "unknown" and not _is_canonical_date(values[key]):
            report.issues.append(
                f"{CURRENT_SECTION}: invalid {key}: expected YYYY-MM-DD or unknown"
            )
    if not values["target_role"] or values["target_role"] == "unknown":
        report.issues.append("target_role must be concrete")


def _check_key(
    row: dict[str, str],
    key_field: str,
    name: str,
    seen: set[str],
    report: RouteAuditReport,
) -> None:
    key = row[key_field]
    if not KEY_RE.fullmatch(key):
        report.issues.append(f"{name}: invalid {key_field}: {key}")
    if key in seen:
        report.issues.append(f"{name}: duplicate {key_field}: {key}")
    seen.add(key)


def _check_orders(
    rows: list[dict[str, str]], name: str, report: RouteAuditReport
) -> None:
    orders = [_order_of(row) for row in rows]
    for row, order in zip(rows, orders):
        if order is None:
            report.issues.append(f"{name}: invalid order: {row.get('order', '')}")
    valid = sorted(order for order in orders if order is not None)
    if valid != list(range(1, len(rows) + 1)):
        report.issues.append(f"{name}: order must be unique and continuous from 1")


def _check_evidence(row: dict[str, str], name: str, report: RouteAuditReport) -> None:
    if not row["evidence"]:
        report.issues.append(f"{name}: empty evidence")
    if row["status"] == "completed" and row["evidence"] in {"", "unknown"}:
        report.issues.append(f"{name}: completed row requires concrete evidence")


def _check_status(row: dict[str, str], name: str, report: RouteAuditReport) -> None:
    if row["status"] not in STATUSES:
        report.issues.append(f"{name}: invalid status: {row['status']}")


def _current_order(route: RouteMap) -> int | None:
    for row in route.phases:
        if row["phase_key"] == route.current.get("current_phase"):
            return _order_of(row)
    return None


def _check_phases(route: RouteMap, report: RouteAuditReport) -> None:
    seen: set[str] = set()
    for row in route.phases:
        _check_key(row, "phase_key", PHASES_SECTION, seen, report)
        if not row["title"]:
            report.issues.append(f"{PHASES_SECTION}: empty title")
        if not row["exit_criteria"]:
            report.issues.append(f"{PHASES_SECTION}: empty exit_criteria")
        _check_status(row, PHASES_SECTION, report)
        _check_evidence(row, PHASES_SECTION, report)
    _check_orders(route.phases, PHASES_SECTION, report)

    by_key = {row["phase_key"]: row for row in route.phases}
    current_key = route.current.get("current_phase", "")
    if current_key not in by_key:
        report.issues.append("current_phase is not in phase table")
        return
    current_row = by_key[current_key]
    if current_row["status"] != "in_progress":
        report.issues.append("current_phase must have status in_progress")
    current_order = _order_of(current_row)
    if current_order is None:
        return
    for row in route.phases:
        order = _order_of(row)
        if order is None:
            continue
        if order < current_order and row["status"] != "completed":
            report.issues.append(
                f"{PHASES_SECTION}: phase before current must be completed: {row['phase_key']}"
            )
        if order > current_order and row["status"] != "not_started":
            report.issues.append(
                f"{PHASES_SECTION}: phase after current must be not_started: {row['phase_key']}"
            )
    following = [row for row in route.phases if _order_of(row) == current_order + 1]
    gate = route.current.get("next_phase_gate", "")
    if following:
        if gate != following[0]["phase_key"]:
            report.issues.append("next_phase_gate must be the next phase by order")
    elif gate != "none_recorded":
        report.issues.append("next_phase_gate must be none_recorded for the last phase")


def _check_blocks(route: RouteMap, report: RouteAuditReport) -> None:
    if not route.blocks:
        report.issues.append(f"{BLOCKS_SECTION}: table must not be empty")
    phase_keys = {row["phase_key"] for row in route.phases}
    phase_order = {row["phase_key"]: _order_of(row) for row in route.phases}
    current_order = _current_order(route)
    seen: set[str] = set()
    for row in route.blocks:
        _check_key(row, "block_key", BLOCKS_SECTION, seen, report)
        if not row["title"]:
            report.issues.append(f"{BLOCKS_SECTION}: empty title")
        if not row["next_gate"]:
            report.issues.append(f"{BLOCKS_SECTION}: empty next_gate")
        if row["phase_key"] not in phase_keys:
            report.issues.append(
                f"{BLOCKS_SECTION}: unknown phase_key: {row['phase_key']}"
            )
        if row["subject_code"] not in ALLOWED_SUBJECT_CODES:
            report.issues.append(
                f"{BLOCKS_SECTION}: invalid subject_code: {row['subject_code']}"
            )
        _check_status(row, BLOCKS_SECTION, report)
        _check_evidence(row, BLOCKS_SECTION, report)
        order = phase_order.get(row["phase_key"])
        if order is not None and current_order is not None and order > current_order:
            if row["status"] != "not_started":
                report.issues.append(
                    f"{BLOCKS_SECTION}: block in a future phase must be not_started: {row['block_key']}"
                )
    _check_orders(route.blocks, BLOCKS_SECTION, report)


def _check_milestones(route: RouteMap, report: RouteAuditReport) -> None:
    if not route.milestones:
        report.issues.append(f"{MILESTONES_SECTION}: table must not be empty")
    phase_keys = {row["phase_key"] for row in route.phases}
    phase_order = {row["phase_key"]: _order_of(row) for row in route.phases}
    current_order = _current_order(route)
    seen: set[str] = set()
    for row in route.milestones:
        _check_key(row, "milestone_key", MILESTONES_SECTION, seen, report)
        if not row["title"]:
            report.issues.append(f"{MILESTONES_SECTION}: empty title")
        if not row["criteria"]:
            report.issues.append(f"{MILESTONES_SECTION}: empty criteria")
        if row["phase_key"] not in phase_keys:
            report.issues.append(
                f"{MILESTONES_SECTION}: unknown phase_key: {row['phase_key']}"
            )
        if row["target_date"] != "unknown" and not _is_canonical_date(
            row["target_date"]
        ):
            report.issues.append(
                f"{MILESTONES_SECTION}: invalid target_date: {row['target_date']}"
            )
        _check_status(row, MILESTONES_SECTION, report)
        _check_evidence(row, MILESTONES_SECTION, report)
        order = phase_order.get(row["phase_key"])
        if order is not None and current_order is not None and order > current_order:
            if row["status"] != "not_started":
                report.issues.append(
                    f"{MILESTONES_SECTION}: milestone in a future phase must be not_started: {row['milestone_key']}"
                )


def _check_market(route: RouteMap, report: RouteAuditReport) -> None:
    for row in route.market:
        if not _is_canonical_date(row["observed_at"]):
            report.issues.append(
                f"{MARKET_SECTION}: observed_at must be a real YYYY-MM-DD date"
            )
        for key in ("source", "region", "target_role", "observation"):
            if not row[key] or row[key] == "unknown":
                report.issues.append(f"{MARKET_SECTION}: {key} must be concrete")
        if row["decision"] not in MARKET_DECISIONS:
            report.issues.append(
                f"{MARKET_SECTION}: decision must be pending, accepted or rejected"
            )


def _check_decisions(route: RouteMap, report: RouteAuditReport) -> None:
    for row in route.decisions:
        if not _is_canonical_date(row["decided_at"]):
            report.issues.append(
                f"{DECISIONS_SECTION}: decided_at must be a real YYYY-MM-DD date"
            )
        if row["source"] not in DECISION_SOURCES:
            report.issues.append(
                f"{DECISIONS_SECTION}: source must be student, route_mentor or market"
            )
        for key in ("topic", "proposal", "reason"):
            if not row[key] or row[key] == "unknown":
                report.issues.append(f"{DECISIONS_SECTION}: {key} must be concrete")
        if row["decision"] not in DECISION_VALUES:
            report.issues.append(
                f"{DECISIONS_SECTION}: decision must be accepted or rejected"
            )


def parse_route_map(path: Path) -> tuple[RouteMap, RouteAuditReport]:
    report = RouteAuditReport()
    text = path.read_text(encoding="utf-8")
    bodies: dict[str, str] = {}
    for name in SECTION_NAMES:
        headings = list(_heading_pattern(name).finditer(text))
        if not headings:
            report.issues.append(f"canonical section is missing: {name}")
        elif len(headings) > 1:
            report.issues.append(f"more than one canonical section: {name}")
        match = _section_pattern(name).search(text)
        bodies[name] = match.group("body") if match else ""

    route = RouteMap()
    route.current = _parse_current(bodies[CURRENT_SECTION], report)
    route.phases = _parse_table(
        bodies[PHASES_SECTION], PHASE_HEADER, PHASES_SECTION, report
    )
    route.blocks = _parse_table(
        bodies[BLOCKS_SECTION], BLOCK_HEADER, BLOCKS_SECTION, report
    )
    route.milestones = _parse_table(
        bodies[MILESTONES_SECTION], MILESTONE_HEADER, MILESTONES_SECTION, report
    )
    route.market = _parse_table(
        bodies[MARKET_SECTION], MARKET_HEADER, MARKET_SECTION, report
    )
    route.decisions = _parse_table(
        bodies[DECISIONS_SECTION], DECISION_HEADER, DECISIONS_SECTION, report
    )

    report.phase_count = len(route.phases)
    report.block_count = len(route.blocks)
    report.milestone_count = len(route.milestones)
    report.market_count = len(route.market)
    report.decision_count = len(route.decisions)

    _check_current(route.current, report)
    _check_phases(route, report)
    _check_blocks(route, report)
    _check_milestones(route, report)
    _check_market(route, report)
    _check_decisions(route, report)
    return route, report


def validate_route_map(root: Path) -> RouteAuditReport:
    path = route_map_path(root)
    if not path.is_file():
        report = RouteAuditReport()
        report.issues.append(f"route map is missing: {path}")
        return report
    _, report = parse_route_map(path)
    return report


def load_route_map(root: Path) -> RouteMap:
    path = route_map_path(root)
    if not path.is_file():
        raise ValueError(f"route map is missing: {path}")
    route, report = parse_route_map(path)
    if not report.ok:
        raise ValueError("route audit failed; projection was not built")
    return route


def format_route_audit(report: RouteAuditReport) -> str:
    lines = [
        f"route_audit: {'PASS' if report.ok else 'FAIL'}",
        f"phases: {report.phase_count}",
        f"blocks: {report.block_count}",
        f"milestones: {report.milestone_count}",
        f"market_observations: {report.market_count}",
        f"decisions: {report.decision_count}",
        f"errors: {len(report.issues)}",
    ]
    lines.extend(f"error: {issue}" for issue in report.issues)
    return "\n".join(lines)


def _sorted_phases(route: RouteMap) -> list[dict[str, str]]:
    return sorted(route.phases, key=lambda row: _order_of(row) or 0)


def _sorted_blocks(route: RouteMap) -> list[dict[str, str]]:
    return sorted(route.blocks, key=lambda row: _order_of(row) or 0)


def format_route_show(root: Path) -> str:
    route = load_route_map(root)
    phases = _sorted_phases(route)
    titles = {row["phase_key"]: row["title"] for row in phases}
    current_key = route.current["current_phase"]
    lines = [
        f"current_phase: {current_key} ({titles.get(current_key, 'unknown')})",
        f"career_readiness: {route.current['career_readiness']}",
        f"next_phase_gate: {route.current['next_phase_gate']}",
        f"target_role: {route.current['target_role']}",
        f"contact_cadence: {route.current['contact_cadence']}",
        f"last_route_review: {route.current['last_route_review']}",
        f"next_route_review: {route.current['next_route_review']}",
        f"phases: {len(phases)}",
        f"blocks: {len(route.blocks)}",
        f"milestones: {len(route.milestones)}",
    ]
    return "\n".join(lines)


def format_route_tracker(root: Path) -> str:
    route = load_route_map(root)
    phases = _sorted_phases(route)
    blocks = _sorted_blocks(route)
    current_key = route.current["current_phase"]
    lines = [f"current_phase: {current_key}", "", "Фазы маршрута:"]
    for row in phases:
        phase_blocks = [b for b in blocks if b["phase_key"] == row["phase_key"]]
        phase_milestones = [
            m for m in route.milestones if m["phase_key"] == row["phase_key"]
        ]
        lines.append(
            f"{row['order']}. {row['phase_key']} | {row['title']} | {row['status']}"
        )
        lines.append(f"   exit_criteria: {row['exit_criteria']}")
        lines.append(
            f"   blocks: {len(phase_blocks)}; milestones: {len(phase_milestones)}"
        )
    lines.extend(("", "Учебные блоки:"))
    for row in blocks:
        lines.append(
            f"{row['order']}. {row['block_key']} | {row['title']} | "
            f"phase={row['phase_key']} | subject_code={row['subject_code']} | {row['status']}"
        )
        lines.append(f"   next_gate: {row['next_gate']}")
        lines.append(f"   evidence: {row['evidence']}")
    lines.extend(("", "Карьерные рубежи:"))
    for row in route.milestones:
        lines.append(
            f"- {row['milestone_key']} | {row['title']} | phase={row['phase_key']} | "
            f"{row['status']} | target_date={row['target_date']}"
        )
        lines.append(f"   criteria: {row['criteria']}")
        lines.append(f"   evidence: {row['evidence']}")
    pending = [
        row
        for row in blocks
        if row["phase_key"] == current_key and row["status"] != "completed"
    ]
    lines.extend(("", f"Текущая фаза {current_key}, еще не completed:"))
    if pending:
        for row in pending:
            lines.append(f"- {row['block_key']} ({row['status']})")
    else:
        lines.append("- нет")
    lines.extend(
        (
            "",
            "Трекер является проекцией ROUTE_MAP. Готовность к рубежам не вычисляется.",
            "Переход фазы требует зафиксированных критериев, доказательств и решения ученика.",
        )
    )
    return "\n".join(lines)
