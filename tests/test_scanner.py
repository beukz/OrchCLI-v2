"""Tests for the project scanner."""

from orchcli.context import scan_project


def test_detects_python_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    (tmp_path / "app.py").write_text("print('hi')\n" * 5)
    (tmp_path / "utils.py").write_text("x = 1\n")
    report = scan_project(tmp_path)
    assert report.primary_language == "Python"
    assert "Python (PEP 621)" in report.frameworks
    assert report.file_count >= 3
    assert report.total_lines >= 6


def test_detects_node_project(tmp_path):
    (tmp_path / "package.json").write_text('{"name":"x"}')
    (tmp_path / "index.js").write_text("console.log(1)\n")
    report = scan_project(tmp_path)
    assert "Node.js" in report.frameworks
    assert "package.json" in report.key_files


def test_ignores_noise_dirs(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    noise = tmp_path / "node_modules" / "pkg"
    noise.mkdir(parents=True)
    (noise / "huge.js").write_text("x\n" * 100)
    report = scan_project(tmp_path)
    # node_modules content should not be counted
    assert report.file_count == 1


def test_flags_missing_tests_and_readme(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    report = scan_project(tmp_path)
    issues = " ".join(report.potential_issues).lower()
    assert "test" in issues
    assert "readme" in issues


def test_context_summary_is_compact(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    summary = scan_project(tmp_path).to_context_summary()
    assert "project at" in summary
    assert len(summary) < 600
