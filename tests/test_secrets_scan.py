"""Tests for the static secret scanner."""

from orchcli.secrets_scan import scan_path, scan_text


def test_detects_aws_key():
    findings = scan_text("aws_key = 'AKIAIOSFODNN7EXAMPLE'")
    assert any("AWS" in f.kind for f in findings)


def test_detects_private_key_block():
    findings = scan_text("-----BEGIN RSA PRIVATE KEY-----")
    assert any("Private key" in f.kind for f in findings)


def test_detects_generic_secret_assignment():
    findings = scan_text('password = "supersecret123"')
    assert findings
    assert findings[0].line == 1


def test_clean_text_has_no_findings():
    findings = scan_text("def add(a, b):\n    return a + b\n")
    assert findings == []


def test_scan_path(tmp_path):
    (tmp_path / "config.py").write_text('TOKEN = "ghp_' + "a" * 36 + '"\n')
    (tmp_path / "ok.py").write_text("x = 1\n")
    findings = scan_path(tmp_path)
    assert any("config.py" in f.path for f in findings)
