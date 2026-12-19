from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Any
import json


VALID_EVIDENCE_TYPES = {
    "source",
    "test",
    "configuration",
    "documentation",
}

VALID_SYMBOL_TYPES = {
    "function",
    "class",
    "method",
    "module",
    "test",
}


@dataclass
class EvidenceRecord:
    repo: str
    path: str
    evidence_type: str
    start_line: int
    end_line: int

    symbol: str | None = None
    symbol_type: str | None = None
    language: str | None = None
    excerpt: str = ""
    extraction_method: str = "manual"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.repo, str) or not self.repo.strip():
            raise ValueError("repo must be a non-empty string")

        if not isinstance(self.path, str) or not self.path.strip():
            raise ValueError("path must be a non-empty string")

        normalized_path = PurePosixPath(self.path)

        if (
            normalized_path.is_absolute()
            or ".." in normalized_path.parts
            or "\\" in self.path
        ):
            raise ValueError("path must be a safe relative POSIX path")

        if self.evidence_type not in VALID_EVIDENCE_TYPES:
            raise ValueError(
                f"Unsupported evidence type: {self.evidence_type}"
            )

        if (
            isinstance(self.start_line, bool)
            or not isinstance(self.start_line, int)
            or self.start_line < 1
        ):
            raise ValueError("start_line must be a positive integer")

        if (
            isinstance(self.end_line, bool)
            or not isinstance(self.end_line, int)
            or self.end_line < self.start_line
        ):
            raise ValueError("end_line must be >= start_line")

        if (
            self.symbol_type is not None
            and self.symbol_type not in VALID_SYMBOL_TYPES
        ):
            raise ValueError(
                f"Unsupported symbol type: {self.symbol_type}"
            )

        if not isinstance(self.metadata, dict):
            raise ValueError("metadata must be a dictionary")

    def to_dict(self) -> dict[str, Any]:
        """Convert the record into a JSON-compatible dictionary."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize the record as JSON."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvidenceRecord":
        """Reconstruct a record from a dictionary."""
        if not isinstance(data, dict):
            raise TypeError("Evidence record data must be a dictionary")

        allowed_fields = set(cls.__dataclass_fields__)
        unknown_fields = set(data) - allowed_fields

        if unknown_fields:
            raise ValueError(
                f"Unknown evidence fields: {sorted(unknown_fields)}"
            )

        return cls(**data)


class EvidenceIndex:
    """In-memory collection of repository evidence records."""

    def __init__(self):
        self._records: list[EvidenceRecord] = []

    def add(self, record: EvidenceRecord) -> None:
        if not isinstance(record, EvidenceRecord):
            raise TypeError("record must be an EvidenceRecord")

        if record not in self._records:
            self._records.append(record)

    def get_all(self) -> list[EvidenceRecord]:
        return list(self._records)

    def find_by_repo(self, repo: str) -> list[EvidenceRecord]:
        return [
            record
            for record in self._records
            if record.repo == repo
        ]

    def find_by_path(self, repo: str, path: str) -> list[EvidenceRecord]:
        return [
            record
            for record in self._records
            if record.repo == repo and record.path == path
        ]

    def find_by_type(self, evidence_type: str) -> list[EvidenceRecord]:
        return [
            record
            for record in self._records
            if record.evidence_type == evidence_type
        ]

    def __len__(self) -> int:
        return len(self._records)


