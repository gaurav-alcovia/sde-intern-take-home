from __future__ import annotations

import copy
import json
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .datetime_utils import format_ist, parse_iso_datetime, parse_messy_date
from .logging_config import get_logger

logger = get_logger("repository")


def norm_id(value: str) -> str:
    """Normalize entity identifiers (case-insensitive, trimmed)."""
    return value.strip().upper()


class DataStore:
    """Thread-safe in-memory store backed by the synthetic JSON dataset and JSONL action log."""

    def __init__(self, data_dir: Path, actions_log_path: Path) -> None:
        self._data_dir = data_dir
        self._actions_log_path = actions_log_path
        self._lock = threading.RLock()

        self.now: datetime
        self.students: dict[str, dict[str, Any]] = {}
        self.parents: dict[str, dict[str, Any]] = {}
        self.coaches: dict[str, dict[str, Any]] = {}
        self.roadmaps: dict[str, dict[str, Any]] = {}
        self.sessions: list[dict[str, Any]] = []
        self.sessions_by_id: dict[str, dict[str, Any]] = {}
        self.progress_logs: list[dict[str, Any]] = []
        self.faqs: list[dict[str, Any]] = []
        self._reschedule_counts: dict[tuple[str, int, int], int] = {}
        self._task_counter = 0
        self._feedback_counter = 0

        self.reset()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def _read_json(self, filename: str) -> Any:
        path = self._data_dir / filename
        return json.loads(path.read_text(encoding="utf-8"))

    def reset(self) -> None:
        """Reload the original dataset from disk and clear the action log."""
        with self._lock:
            meta = self._read_json("meta.json")
            self.now = parse_iso_datetime(meta["now"])

            raw_students = self._read_json("students.json")
            self.students = {}
            for row in raw_students:
                record = copy.deepcopy(row)
                sid = norm_id(record["student_id"])
                record["student_id"] = sid
                raw_name = str(record["name"]).strip()
                record["name"] = raw_name.title() if raw_name == raw_name.lower() else raw_name
                record["coach_id"] = norm_id(record["coach_id"])
                record["parent_ids"] = [norm_id(pid) for pid in record.get("parent_ids", [])]
                self.students[sid] = record

            raw_parents = self._read_json("parents.json")
            self.parents = {}
            for row in raw_parents:
                record = copy.deepcopy(row)
                pid = norm_id(record["parent_id"])
                record["parent_id"] = pid
                record["student_ids"] = [norm_id(sid) for sid in record.get("student_ids", [])]
                self.parents[pid] = record

            raw_coaches = self._read_json("coaches.json")
            self.coaches = {}
            for row in raw_coaches:
                record = copy.deepcopy(row)
                cid = norm_id(record["coach_id"])
                record["coach_id"] = cid
                record["student_ids"] = [norm_id(sid) for sid in record.get("student_ids", [])]
                self.coaches[cid] = record

            raw_roadmaps = self._read_json("roadmaps.json")
            self.roadmaps = {}
            for row in raw_roadmaps:
                record = copy.deepcopy(row)
                sid = norm_id(record["student_id"])
                record["student_id"] = sid
                self.roadmaps[sid] = record

            self.sessions = self._load_sessions(self._read_json("sessions.json"))
            self.sessions_by_id = {s["session_id"]: s for s in self.sessions}
            self.progress_logs = self._load_progress(self._read_json("progress_logs.json"))
            self.faqs = self._load_faqs(self._read_json("faqs.json"))

            self._reschedule_counts = {}
            self._task_counter = 0
            self._feedback_counter = 0

            self._actions_log_path.parent.mkdir(parents=True, exist_ok=True)
            self._actions_log_path.write_text("", encoding="utf-8")
            logger.info(
                "Store reset completed (students=%d, sessions=%d, faqs=%d)",
                len(self.students),
                len(self.sessions),
                len(self.faqs),
            )

    @staticmethod
    def _load_sessions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        loaded: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for row in rows:
            session_id = norm_id(str(row["session_id"]))
            if session_id in seen_ids:
                # Duplicate rows (e.g. S057) are ignored once first occurrence is loaded.
                continue
            seen_ids.add(session_id)
            record = copy.deepcopy(row)
            record["session_id"] = session_id
            record["student_id"] = norm_id(str(record["student_id"]))
            start_dt = parse_iso_datetime(record["start"])
            record["start_dt"] = start_dt
            record["start"] = format_ist(start_dt)
            loaded.append(record)
        return loaded

    @staticmethod
    def _load_faqs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Deduplicate FAQs with identical normalized questions, keeping the newest policy."""
        latest_by_question: dict[str, dict[str, Any]] = {}
        for row in rows:
            record = copy.deepcopy(row)
            q_key = " ".join(str(record["question"]).strip().lower().split())
            existing = latest_by_question.get(q_key)
            if existing is None or str(record["updated_at"]) > str(existing["updated_at"]):
                latest_by_question[q_key] = record
        return list(latest_by_question.values())

    @staticmethod
    def _load_progress(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        loaded: list[dict[str, Any]] = []
        for row in rows:
            record = copy.deepcopy(row)
            record["log_id"] = norm_id(str(record["log_id"]))
            record["student_id"] = norm_id(str(record["student_id"]))
            parsed_date: date = parse_messy_date(record["date"])
            record["date_obj"] = parsed_date
            record["date"] = parsed_date.isoformat()
            loaded.append(record)
        return loaded

    def get_monthly_reschedule_count(self, student_id: str, year: int, month: int) -> int:
        with self._lock:
            return self._reschedule_counts.get((student_id, year, month), 0)

    def increment_monthly_reschedule_count(self, student_id: str, year: int, month: int) -> int:
        with self._lock:
            key = (student_id, year, month)
            self._reschedule_counts[key] = self._reschedule_counts.get(key, 0) + 1
            return self._reschedule_counts[key]

    def next_task_id(self) -> str:
        with self._lock:
            self._task_counter += 1
            return f"T-{self._task_counter:04d}"

    def next_feedback_id(self) -> str:
        with self._lock:
            self._feedback_counter += 1
            return f"FB-{self._feedback_counter:04d}"

    def record_action(
        self,
        *,
        caller_id: str,
        role: str,
        tool: str,
        args: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        """Append a successful action invocation to actions_log.jsonl using meta.now."""
        entry = {
            "timestamp": format_ist(self.now),
            "caller_id": caller_id,
            "role": role,
            "tool": tool,
            "args": args,
            "result": result,
        }
        with self._lock:
            self._actions_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._actions_log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
