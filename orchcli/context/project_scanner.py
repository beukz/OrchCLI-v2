"""Project scanning and analysis.

Builds a lightweight, dependency-free picture of a project: its detected
language/framework, a file inventory, and a handful of heuristic "potential
issues". This powers ``orch analyze`` and provides initial context for the
agent without loading entire files into the model.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

_IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build", ".idea", ".vscode",
    ".next", "target", "vendor", ".tox", "coverage",
}

# Marker file -> (language, framework/tooling label)
_MARKERS: dict[str, tuple[str, str]] = {
    "package.json": ("JavaScript/TypeScript", "Node.js"),
    "pyproject.toml": ("Python", "Python (PEP 621)"),
    "requirements.txt": ("Python", "Python (pip)"),
    "Pipfile": ("Python", "Pipenv"),
    "manage.py": ("Python", "Django"),
    "go.mod": ("Go", "Go modules"),
    "Cargo.toml": ("Rust", "Cargo"),
    "pom.xml": ("Java", "Maven"),
    "build.gradle": ("Java/Kotlin", "Gradle"),
    "Gemfile": ("Ruby", "Bundler"),
    "composer.json": ("PHP", "Composer"),
    "mix.exs": ("Elixir", "Mix"),
}

_EXT_LANG = {
    ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".jsx": "JavaScript", ".go": "Go", ".rs": "Rust", ".java": "Java",
    ".rb": "Ruby", ".php": "PHP", ".ex": "Elixir", ".c": "C", ".cpp": "C++",
    ".h": "C/C++ header", ".cs": "C#", ".swift": "Swift", ".kt": "Kotlin",
    ".md": "Markdown", ".json": "JSON", ".yaml": "YAML", ".yml": "YAML",
    ".html": "HTML", ".css": "CSS", ".sh": "Shell",
}


@dataclass
class ProjectReport:
    root: str
    languages: list[tuple[str, int]] = field(default_factory=list)  # (lang, file count)
    frameworks: list[str] = field(default_factory=list)
    file_count: int = 0
    total_lines: int = 0
    key_files: list[str] = field(default_factory=list)
    extensions: list[tuple[str, int]] = field(default_factory=list)
    potential_issues: list[str] = field(default_factory=list)

    @property
    def primary_language(self) -> str:
        return self.languages[0][0] if self.languages else "Unknown"

    def to_text(self) -> str:
        lines = [f"Project Summary: {self.root}", ""]
        fw = ", ".join(self.frameworks) if self.frameworks else "Unknown"
        lines.append(f"Detected stack : {fw}")
        lines.append(f"Primary language: {self.primary_language}")
        lines.append(f"Files          : {self.file_count}")
        lines.append(f"Lines of code  : {self.total_lines}")
        if self.languages:
            lang_str = ", ".join(f"{name} ({n})" for name, n in self.languages[:6])
            lines.append(f"Languages      : {lang_str}")
        if self.key_files:
            lines.append("")
            lines.append("Key files:")
            lines.extend(f"  - {f}" for f in self.key_files)
        lines.append("")
        if self.potential_issues:
            lines.append("Potential issues:")
            lines.extend(f"  - {issue}" for issue in self.potential_issues)
        else:
            lines.append("Potential issues: none detected by heuristics")
        return "\n".join(lines)

    def to_context_summary(self) -> str:
        """Compact summary suitable for seeding the agent's context."""
        fw = ", ".join(self.frameworks) if self.frameworks else "unknown stack"
        files = ", ".join(self.key_files[:12]) or "(no notable files)"
        return (
            f"Working in project at {self.root}. Detected: {fw}; "
            f"primary language {self.primary_language}; {self.file_count} files. "
            f"Key files: {files}."
        )


def scan_project(root: str | Path = ".", *, max_files: int = 5000) -> ProjectReport:
    """Analyze the project rooted at ``root``."""
    root_path = Path(root).expanduser().resolve()
    report = ProjectReport(root=str(root_path))
    if not root_path.exists() or not root_path.is_dir():
        report.potential_issues.append(f"Path is not a directory: {root_path}")
        return report

    lang_counter: Counter[str] = Counter()
    ext_counter: Counter[str] = Counter()
    frameworks: list[str] = []
    key_files: list[str] = []
    file_count = 0
    total_lines = 0

    # Top-level marker detection.
    for marker, (_, framework) in _MARKERS.items():
        if (root_path / marker).exists():
            frameworks.append(framework)
            key_files.append(marker)

    for path in _iter_files(root_path):
        if file_count >= max_files:
            report.potential_issues.append(
                f"Stopped scanning after {max_files} files (project is large)."
            )
            break
        file_count += 1
        ext = path.suffix.lower()
        ext_counter[ext or "(none)"] += 1
        lang = _EXT_LANG.get(ext)
        if lang:
            lang_counter[lang] += 1
        total_lines += _count_lines(path)

    report.file_count = file_count
    report.total_lines = total_lines
    report.languages = lang_counter.most_common()
    report.extensions = ext_counter.most_common(15)
    report.frameworks = frameworks
    report.key_files = _collect_key_files(root_path, key_files)
    report.potential_issues.extend(_heuristic_issues(root_path, report))
    return report


def _iter_files(root: Path):
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            children = list(current.iterdir())
        except OSError:
            continue
        for child in children:
            if child.is_dir():
                if child.name in _IGNORE_DIRS or child.name.startswith("."):
                    continue
                stack.append(child)
            elif child.is_file():
                yield child


def _count_lines(path: Path) -> int:
    if path.suffix.lower() not in _EXT_LANG:
        return 0
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            return sum(1 for _ in handle)
    except OSError:
        return 0


def _collect_key_files(root: Path, markers: list[str]) -> list[str]:
    notable = [
        "README.md", "README.rst", "LICENSE", "Dockerfile", "docker-compose.yml",
        "Makefile", ".gitignore", "app.py", "main.py", "manage.py", "index.js",
        "index.ts", "main.go", "Cargo.toml", "setup.py", "tox.ini",
    ]
    found: list[str] = list(markers)
    for name in notable:
        if (root / name).exists() and name not in found:
            found.append(name)
    return found


def _heuristic_issues(root: Path, report: ProjectReport) -> list[str]:
    issues: list[str] = []
    has_tests = any(
        (root / d).exists() for d in ("tests", "test")
    ) or _has_test_files(root)
    if report.file_count and not has_tests:
        issues.append("No test directory or test files detected.")
    if "Python" in dict(report.languages) and not (
        (root / "README.md").exists() or (root / "README.rst").exists()
    ):
        issues.append("No README found.")
    if (root / "requirements.txt").exists() and (root / "pyproject.toml").exists():
        issues.append("Both requirements.txt and pyproject.toml present; dependency source may be ambiguous.")
    if not _has_ci(root):
        issues.append("No CI configuration detected (.github/workflows, .gitlab-ci.yml, etc.).")
    return issues


def _has_test_files(root: Path) -> bool:
    for path in _iter_files(root):
        name = path.name.lower()
        if name.startswith("test_") or name.endswith("_test.py") or ".test." in name or ".spec." in name:
            return True
    return False


def _has_ci(root: Path) -> bool:
    candidates = [
        root / ".github" / "workflows",
        root / ".gitlab-ci.yml",
        root / ".circleci",
        root / "Jenkinsfile",
        root / ".travis.yml",
    ]
    return any(c.exists() for c in candidates)
