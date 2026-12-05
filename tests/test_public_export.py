"""Hardened public exporter tests using synthetic tmp_path trees only."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "export_public.ps1"

INTERNAL_FILES = (
    "A" + "GENTS.md",
    "C" + "LAUDE.md",
    "P" + "LAN.md",
    "D" + "ECISIONS.md",
    "W" + "ALKTHROUGH.md",
    ".env",
)


def _write(path: Path, text: str = "clean content\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _build_dummy_source(root: Path) -> Path:
    """Create a complete synthetic repository tree matching the export allowlist."""
    # Allowlisted directories
    _write(root / "app" / "main.py", "def health() -> dict:\n    return {'ok': True}\n")
    _write(root / "app" / "__pycache__" / "main.cpython-312.pyc", "bytecode")
    _write(root / "tests" / "test_sample.py", "def test_ok():\n    assert True\n")
    _write(root / "data" / "docs" / "01_policy.md", "# Synthetic policy\n")
    _write(root / "data" / "legal" / "L91_sample.md", "# Dieu 1\n1. Synthetic legal text.\n")
    _write(root / "data" / "legal" / "SOURCES.md", "# Legal sources\n")
    _write(root / "data" / "legal" / "audit_sample.txt", "sample audit\n")
    (root / "data" / "legal" / "raw").mkdir(parents=True, exist_ok=True)
    (root / "data" / "legal" / "raw" / "L91_dummy.pdf").write_bytes(b"%PDF-1.4\n%dummy\n")
    _write(root / "pipeline" / "__init__.py", "")
    _write(root / "pipeline" / "sources.json", '{"sources": []}\n')

    # Include the real exporter script in scripts/ so self-scan avoidance is verified.
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SCRIPT_PATH, root / "scripts" / "export_public.ps1")

    # eval/ with both allowed files and forbidden holdout/internal artifacts
    _write(root / "eval" / "frozen_config.json", '{"corpus": "legal"}\n')
    _write(root / "eval" / "results" / "answers_live_L1.md", "# L1 summary\n")
    _write(root / "eval" / "results" / "answers_live_L3.md", "# L3 forbidden\n")
    _write(root / "eval" / "results" / "live_errors_L1.md", "# live errors\n")
    _write(root / "eval" / "results" / "ci_report.md", "# ci report\n")
    _write(root / "eval" / "results" / "TEST_RUNS.log", '{"stage": "L3"}\n')
    _write(root / "eval" / "legal_test.jsonl", '{"id": "SYN_HOLDOUT"}\n')
    _write(root / "eval" / "llm_cache_L3" / "deadbeef.json", '{"reply": {}}\n')
    _write(root / "eval" / "grading" / "ref.json", '{"rows": []}\n')
    _write(root / "eval" / "judge_cache" / "cached.json", '{"verdict": "ok"}\n')

    # Allowlisted single files
    for rel in (
        "README.md",
        "Dockerfile",
        ".dockerignore",
        ".gitignore",
        ".gitattributes",
        "pyproject.toml",
        "requirements.txt",
        ".github/workflows/ci.yml",
        "compose.yaml",
        ".env.example",
    ):
        _write(root / rel, f"# placeholder for {rel}\n")

    # Forbidden top-level directories and internal files
    _write(root / "docs" / "internal.md", "# internal note\n")
    _write(root / "docs" / "assets" / "app" / "screen.png", "png placeholder\n")
    _write(root / "reviews" / "gate.md", "# review\n")
    _write(root / "tmp" / "scratch.txt", "temp\n")
    _write(root / "output" / "artifact.txt", "output\n")
    for name in INTERNAL_FILES:
        _write(root / name, "internal only\n")

    return root


def _run_export(source: Path, dest: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(SCRIPT_PATH),
        "-Source",
        str(source),
    ]
    if dest is not None:
        cmd.extend(["-Dest", str(dest)])
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _create_junction(link_path: Path, target_path: Path) -> None:
    proc = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"mklink /J failed: {proc.stdout} {proc.stderr}"


def test_export_preserves_required_legal_files_and_excludes_holdout(tmp_path: Path) -> None:
    source = _build_dummy_source(tmp_path / "dummy-repo")
    # Nested .env files and nested .git directory inside allowlisted dirs must be excluded cleanly.
    _write(source / "app" / ".env", "API_SECRET=nested-secret\n")
    _write(source / "app" / ".env.local", "LOCAL_SECRET=nested-local\n")
    _write(source / "app" / ".env.example", "NESTED_EXAMPLE=1\n")
    _write(source / "app" / ".git" / "config", "secret = " + "gsk_" + "NestedGitDirSecret123456\n")

    dest = tmp_path / "dummy-public-staging"
    _write(dest / ".git" / "HEAD", "ref: refs/heads/main\n")
    _write(dest / "stale.txt", "should be replaced on clean export\n")

    proc = _run_export(source, dest)
    assert proc.returncode == 0, f"export failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"

    # Existing destination .git survives re-export while stale non-.git files are removed
    assert (dest / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"
    assert not (dest / "stale.txt").exists()

    # Required files and directories exist in export
    for rel in (
        "app/main.py",
        "tests/test_sample.py",
        "data/docs/01_policy.md",
        "data/legal/L91_sample.md",
        "data/legal/SOURCES.md",
        "data/legal/audit_sample.txt",
        "data/legal/raw/L91_dummy.pdf",
        "pipeline/__init__.py",
        "pipeline/sources.json",
        "scripts/export_public.ps1",
        "eval/frozen_config.json",
        "eval/results/answers_live_L1.md",
        "compose.yaml",
        ".env.example",
        ".github/workflows/ci.yml",
        "docs/assets/app/screen.png",
    ):
        assert (dest / rel).is_file(), f"missing expected exported file: {rel}"

    # Holdouts, internal directories, caches, nested .git/.env, and internal files are absent
    for rel in (
        "app/.env",
        "app/.env.local",
        "app/.env.example",
        "app/.git",
        "eval/legal_test.jsonl",
        "eval/llm_cache_L3",
        "eval/grading",
        "eval/judge_cache",
        "eval/results/TEST_RUNS.log",
        "eval/results/answers_live_L3.md",
        "eval/results/live_errors_L1.md",
        "eval/results/ci_report.md",
        "app/__pycache__",
        "docs/internal.md",
        "reviews",
        "tmp",
        "output",
        *INTERNAL_FILES,
    ):
        assert not (dest / rel).exists(), f"forbidden path leaked into export: {rel}"

    # Source tree remains untouched
    assert (source / "eval" / "legal_test.jsonl").is_file()
    assert (source / "eval" / "llm_cache_L3" / "deadbeef.json").is_file()
    assert (source / "docs" / "internal.md").is_file()
    assert (source / ".env").is_file()


def test_default_dest_uses_staging_and_rejects_live_public_repo(tmp_path: Path) -> None:
    source = _build_dummy_source(tmp_path / "dummy-repo")
    live_public = tmp_path / "trust-layer-rag-public"
    sentinel = live_public / "sentinel.txt"
    _write(sentinel, "do not touch live public repo\n")

    # Empty -Dest defaults to <parent>/trust-layer-rag-public-staging and leaves live public intact
    proc = _run_export(source)
    assert proc.returncode == 0, f"default export failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"

    staging = tmp_path / "trust-layer-rag-public-staging"
    assert (staging / "app" / "main.py").is_file()
    assert (staging / "eval" / "frozen_config.json").is_file()
    assert not (staging / "eval" / "legal_test.jsonl").exists()
    assert sentinel.read_text(encoding="utf-8") == "do not touch live public repo\n"
    assert [p.name for p in live_public.iterdir()] == ["sentinel.txt"]

    # Explicit -Dest pointing to <parent>/trust-layer-rag-public must fail and keep sentinel intact
    proc_live = _run_export(source, live_public)
    assert proc_live.returncode != 0
    assert sentinel.read_text(encoding="utf-8") == "do not touch live public repo\n"
    assert [p.name for p in live_public.iterdir()] == ["sentinel.txt"]


def test_export_rejects_unsafe_destinations_and_reparse_points(tmp_path: Path) -> None:
    source = _build_dummy_source(tmp_path / "dummy-repo")

    # 1. Invalid destination suffixes (non-staging and wrong case)
    for bad_name in ("not-allowed-name", "trust-layer-rag-public", "WRONG-PUBLIC-STAGING"):
        bad_dest = tmp_path / bad_name
        proc = _run_export(source, bad_dest)
        assert proc.returncode != 0
        assert not bad_dest.exists()

    # 2. Destination inside source
    inside = source / "nested-public-staging"
    proc = _run_export(source, inside)
    assert proc.returncode != 0
    assert not inside.exists()

    # 3. Destination contains source
    outer_staging = tmp_path / "outer-public-staging"
    nested_source = _build_dummy_source(outer_staging / "inner-repo")
    proc = _run_export(nested_source, outer_staging)
    assert proc.returncode != 0
    assert (nested_source / "app" / "main.py").is_file()

    # 4. Destination equals source (even with -public-staging suffix)
    same_staging = _build_dummy_source(tmp_path / "same-public-staging")
    proc = _run_export(same_staging, same_staging)
    assert proc.returncode != 0
    assert (same_staging / "app" / "main.py").is_file()

    # 5. Existing destination is a directory junction (reparse point)
    outside_target = tmp_path / "outside-target"
    _write(outside_target / "keep.txt", "do not delete\n")
    junction_dest = tmp_path / "link-public-staging"
    _create_junction(junction_dest, outside_target)
    try:
        proc = _run_export(source, junction_dest)
        assert proc.returncode != 0
        assert (outside_target / "keep.txt").is_file()
    finally:
        if junction_dest.exists():
            os.rmdir(junction_dest)

    # 6. Junction in an ancestor of -Dest (existing and non-existing leaf)
    real_parent = tmp_path / "real-parent"
    _write(real_parent / "out-public-staging" / "sentinel.txt", "ancestor sentinel\n")
    junction_parent = tmp_path / "junction_parent"
    _create_junction(junction_parent, real_parent)
    try:
        proc_existing = _run_export(source, junction_parent / "out-public-staging")
        assert proc_existing.returncode != 0
        assert (real_parent / "out-public-staging" / "sentinel.txt").read_text(
            encoding="utf-8"
        ) == "ancestor sentinel\n"

        proc_missing = _run_export(source, junction_parent / "new-public-staging")
        assert proc_missing.returncode != 0
        assert not (real_parent / "new-public-staging").exists()
    finally:
        if junction_parent.exists():
            os.rmdir(junction_parent)

    # 7. Nested junction inside an existing -Dest/sub/link rejected before sentinel deletion
    nested_link_dest = tmp_path / "nested-link-public-staging"
    _write(nested_link_dest / "sentinel.txt", "must survive nested junction\n")
    (nested_link_dest / "sub").mkdir(parents=True, exist_ok=True)
    nested_link = nested_link_dest / "sub" / "link"
    _create_junction(nested_link, outside_target)
    try:
        proc = _run_export(source, nested_link_dest)
        assert proc.returncode != 0
        assert (nested_link_dest / "sentinel.txt").read_text(
            encoding="utf-8"
        ) == "must survive nested junction\n"
        assert (outside_target / "keep.txt").is_file()
    finally:
        if nested_link.exists():
            os.rmdir(nested_link)

    # 8. Nested junction inside an existing -Dest/.git/hooks_link rejected before mutation
    git_link_dest = tmp_path / "git-link-public-staging"
    _write(git_link_dest / "sentinel.txt", "must survive git junction\n")
    (git_link_dest / ".git").mkdir(parents=True, exist_ok=True)
    git_hooks_link = git_link_dest / ".git" / "hooks_link"
    _create_junction(git_hooks_link, outside_target)
    try:
        proc = _run_export(source, git_link_dest)
        assert proc.returncode != 0
        assert (git_link_dest / "sentinel.txt").read_text(
            encoding="utf-8"
        ) == "must survive git junction\n"
    finally:
        if git_hooks_link.exists():
            os.rmdir(git_hooks_link)

    # 9. Reparse point (junction) inside an allowlisted source directory
    junction_in_source = source / "app" / "linked_subdir"
    clean_dest = tmp_path / "rejected-public-staging"
    _create_junction(junction_in_source, outside_target)
    try:
        proc = _run_export(source, clean_dest)
        assert proc.returncode != 0
        assert not clean_dest.exists()
    finally:
        if junction_in_source.exists():
            os.rmdir(junction_in_source)


def test_secret_scan_never_prints_matched_value(tmp_path: Path) -> None:
    source = _build_dummy_source(tmp_path / "dummy-repo")
    dest = tmp_path / "secret-public-staging"
    dummy_secret = "gsk_" + "SyntheticSecretToken9876543210"
    sentinel_text = "NEVER_ECHO_THIS_LINE_CONTENT"
    _write(
        source / "app" / "leak_fixture.py",
        f"# line 1\n# line 2\nTOKEN = '{dummy_secret}'  # {sentinel_text}\n",
    )

    proc = _run_export(source, dest)
    assert proc.returncode != 0
    assert not dest.exists()
    combined = f"{proc.stdout}\n{proc.stderr}"
    assert "1" in combined
    assert r"app\leak_fixture.py:3" in combined
    assert dummy_secret not in combined
    assert sentinel_text not in combined


@pytest.mark.parametrize("failure_mode", ["secret_scan", "nested_git_file", "nested_env_dir", "nested_internal"])
def test_failed_export_preserves_existing_destination_atomically(
    tmp_path: Path, failure_mode: str
) -> None:
    source = _build_dummy_source(tmp_path / f"source-{failure_mode}")
    dest = tmp_path / f"atomic-{failure_mode}-public-staging"
    _write(dest / "keep.txt", "pre-existing destination content\n")
    _write(dest / ".git" / "HEAD", "ref: refs/heads/main\n")

    if failure_mode == "secret_scan":
        _write(source / "app" / "leak.py", "TOKEN = '" + "gsk_" + "AtomicFailureSecret12345'\n")
    elif failure_mode == "nested_git_file":
        _write(source / "app" / ".git", "gitdir: ../.git/modules/app\n")
    elif failure_mode == "nested_env_dir":
        _write(source / "app" / ".env" / "nested.txt", "forbidden env dir\n")
    elif failure_mode == "nested_internal":
        _write(source / "app" / ("A" + "GENTS.md"), "internal note\n")

    proc = _run_export(source, dest)
    assert proc.returncode != 0
    assert (dest / "keep.txt").read_text(encoding="utf-8") == "pre-existing destination content\n"
    assert (dest / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"
    assert {p.name for p in dest.iterdir()} == {"keep.txt", ".git"}
