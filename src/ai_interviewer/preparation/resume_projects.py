import re
from dataclasses import asdict, dataclass


_URL_PATTERN = re.compile(r"(?:https?://|git@)[^\s<>]+", re.IGNORECASE)
_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|"
    r"May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_DATE_PATTERN = re.compile(
    rf"\s*\(\s*{_MONTH_PATTERN}\b.*?\)\s*$",
    re.IGNORECASE,
)
_PIPE_DATE_PATTERN = re.compile(
    rf"\s*\|\s*{_MONTH_PATTERN}\b.*$",
    re.IGNORECASE,
)
_BULLET_PATTERN = re.compile(r"^\s*(?:[-*?•▪‣])\s*(.+?)\s*$")
_PROJECT_SECTION_NAMES = {
    "project", "projects", "personal projects", "selected projects",
    "academic projects", "key projects", "side projects",
    "relevant projects", "engineering projects", "project highlights",
    "project experience", "project work", "projects and research",
    "projects research", "academic and personal projects",
    "projects and experience", "projects and coursework",
}
_OTHER_SECTION_NAMES = {
    "summary", "profile", "objective", "education", "experience",
    "work experience", "professional experience", "employment",
    "work history", "employment history", "leadership experience",
    "professional summary", "summary of qualifications", "skills",
    "technical skills", "technical proficiencies", "skills and tools",
    "achievements", "certifications", "certificates", "licenses",
    "activities", "extracurricular activities", "volunteer experience",
    "leadership", "awards", "publications", "coursework", "interests",
    "references",
}


@dataclass(frozen=True)
class ResumeProject:
    """A project explicitly described inside a resume's PROJECTS section."""

    name: str
    overview: str | None
    repo_url: str | None
    claims: tuple[str, ...]
    source_text: str
    start_line: int
    end_line: int
    section: str = "PROJECTS"
    section_start_line: int = 1

    def to_dict(self) -> dict:
        result = asdict(self)
        result["claims"] = list(self.claims)
        result["resume_source"] = {
            "section": self.section,
            "section_start_line": self.section_start_line,
            "start_line": self.start_line,
            "end_line": self.end_line,
        }
        return result


class ResumeProjectExtractor:
    """Deterministically extract project records from plain-text resumes.

    This parser does not infer project details or verify repository ownership.
    It preserves the source text so later stages can ground their decisions.
    """

    @staticmethod
    def _is_bullet(line: str) -> bool:
        return _BULLET_PATTERN.match(line) is not None

    @staticmethod
    def _is_section_heading(line: str) -> bool:
        value = ResumeProjectExtractor._normalize_heading(line)
        return value in _OTHER_SECTION_NAMES

    @staticmethod
    def _normalize_heading(line: str) -> str:
        value = re.sub(r"^\s*#+\s*|\s*#+\s*$", "", line.strip())
        value = value.strip("*_ `:")
        value = re.sub(r"\s+", " ", value)
        return value.casefold().replace("&", "and").strip()

    @classmethod
    def _is_projects_heading(cls, line: str) -> bool:
        normalized = cls._normalize_heading(line)
        return normalized in _PROJECT_SECTION_NAMES or bool(
            re.fullmatch(r"[a-z][a-z /-]* projects", normalized)
        )

    @staticmethod
    def _parse_heading(line: str) -> tuple[str, str | None]:
        heading = line.strip()
        heading = heading.strip("*_ `")
        heading = re.sub(r"\[[^\]]+\]\(https?://[^)]+\)", "", heading, flags=re.I)
        heading = _URL_PATTERN.sub("", heading)
        heading = re.sub(r"\s*[|,]\s*$", "", heading).strip()
        heading = _PIPE_DATE_PATTERN.sub("", heading).strip()
        heading = _DATE_PATTERN.sub("", heading).strip()

        heading = re.sub(r"^(?:project|project name)\s*:\s*", "", heading, flags=re.I)

        delimiter = re.search(r"\s+(?:-|–|—)\s+", heading)
        if delimiter:
            name, overview = heading[:delimiter.start()], heading[delimiter.end():]
            name = name.strip()
            overview = overview.strip()
            return name, overview or None

        return heading, None

    def extract(self, resume_text: str) -> list[ResumeProject]:
        if not isinstance(resume_text, str):
            raise ValueError("resume_text must be a string.")

        lines = resume_text.splitlines()
        in_projects = False
        section_heading = "PROJECTS"
        section_start_line = 1
        blocks = []
        current = None

        for line_number, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()

            if not in_projects:
                if self._is_projects_heading(stripped):
                    in_projects = True
                    section_heading = stripped.strip("# *_`").strip()
                    section_start_line = line_number
                continue

            if not stripped:
                if current is not None:
                    current["lines"].append((line_number, raw_line))
                continue

            if self._is_section_heading(stripped):
                break

            if self._is_bullet(raw_line):
                if current is not None:
                    current["lines"].append((line_number, raw_line))
                continue

            if _URL_PATTERN.search(stripped):
                if current is not None:
                    current["lines"].append((line_number, raw_line))
                    continue
                if not _URL_PATTERN.sub("", stripped).strip(" |,()"):
                    continue

            # Within PROJECTS, a non-bullet, non-URL line starts a project.
            if current is not None:
                blocks.append(current)

            current = {
                "heading": raw_line,
                "start_line": line_number,
                "lines": [(line_number, raw_line)],
            }

        if current is not None:
            blocks.append(current)

        projects = []
        for block in blocks:
            name, overview = self._parse_heading(block["heading"])
            if not name:
                continue

            block_lines = list(block["lines"])

            # Remove trailing blank lines while preserving internal spacing.
            while block_lines and not block_lines[-1][1].strip():
                block_lines.pop()

            if not block_lines:
                continue

            source_lines = [line for _, line in block_lines]
            source_text = "\n".join(source_lines).strip()

            repo_url = None
            claims = []

            for _, line in block_lines:
                url_match = _URL_PATTERN.search(line.strip())
                if url_match and repo_url is None:
                    repo_url = url_match.group(0).rstrip(".,);]}>")
                    continue

                bullet_match = _BULLET_PATTERN.match(line)
                if bullet_match:
                    claim = bullet_match.group(1).strip()
                    if claim:
                        claims.append(claim)

            projects.append(ResumeProject(
                name=name,
                overview=overview,
                repo_url=repo_url,
                claims=tuple(claims),
                source_text=source_text,
                start_line=block["start_line"],
                end_line=block_lines[-1][0],
                section=section_heading,
                section_start_line=section_start_line,
            ))

        return projects

    def extract_dicts(self, resume_text: str) -> list[dict]:
        return [project.to_dict() for project in self.extract(resume_text)]


