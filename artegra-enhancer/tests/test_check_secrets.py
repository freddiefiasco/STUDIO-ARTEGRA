"""The secret scans: the file export, and with --history every commit of every branch and tag."""
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import check_secrets

ROOT = Path(__file__).resolve().parents[1]


def test_the_file_scans_alone_by_default():
    commands = check_secrets.scan_commands(Path("export"), "gitleaks.exe", "trufflehog.exe")
    assert [c[1][:2] for c in commands] == [["gitleaks.exe", "dir"], ["trufflehog.exe", "filesystem"]]
    assert all(c[2] is None for c in commands)


def test_history_scans_every_ref_offline():
    commands = check_secrets.scan_commands(Path("export"), "gitleaks.exe", "trufflehog.exe", history=True)
    gitleaks, trufflehog = commands[2][1], commands[3][1]
    assert gitleaks[:3] == ["gitleaks.exe", "git", "."] and "--log-opts=--all" in gitleaks and "--redact" in gitleaks
    assert trufflehog[:3] == ["trufflehog.exe", "git", "file://."]
    assert {"--fail", "--no-update", "--no-verification"} <= set(trufflehog)
    top = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip())
    assert commands[2][2] == commands[3][2] == top
    assert [c[0] for c in commands[2:]] == ["gitleaks.exe (history)", "trufflehog.exe (history)"]


def test_a_finding_fails_the_run_and_its_value_is_never_printed(capsys):
    fake = "ghp_" + "x" * 36
    answers = iter([SimpleNamespace(returncode=0, stdout="", stderr=""),
                    SimpleNamespace(returncode=1, stdout=fake, stderr=fake)])
    with mock.patch.object(check_secrets.subprocess, "run", side_effect=lambda *a, **k: next(answers)) as run:
        code = check_secrets.run_scans([("a", ["a"], None), ("b (history)", ["b"], Path("."))])
    out = capsys.readouterr().out
    assert code == 1
    assert "a: passed" in out and "b (history): FAILED" in out
    assert fake not in out
    assert run.call_args_list[1].kwargs["cwd"] == Path(".")


def test_the_gitleaks_exceptions_are_the_same_in_both_settings_files_and_narrow():
    """The file scan reads artegra-enhancer/.gitleaks.toml, the history scan the repository root's: they carry the same
    exceptions. The accessible-name one (v6 boards) passes only a plain image file name given as an accessible name."""
    import re
    import tomllib
    here = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    top = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip())
    assert tomllib.loads((top / ".gitleaks.toml").read_text(encoding="utf-8")) == here
    assert here["extend"] == {"useDefault": True}
    assert all(a["targetRules"] == ["generic-api-key"] for a in here["allowlists"])
    # v6 with 5.0.2: the accessible-name exception (no paths) and 5.0.2's blind-kit labels (one file only, its paths)
    (named,) = [a for a in here["allowlists"] if "regexes" in a and "paths" not in a]
    (kit,) = [a for a in here["allowlists"] if "regexes" in a and "paths" in a]
    assert kit["paths"] == ["(?:^|/)tools/proof/pairs[.]py$"] and kit["condition"] == "AND"
    assert named["regexTarget"] == "match" and "paths" not in named
    (pattern,) = named["regexes"]
    passes = lambda text: re.search(pattern, text) is not None
    # The key-like values are built here, so this file holds none for the scanners to find.
    value = "".join(("Zk3P9q", "Lw2XvB", "7mT4rN", "8sQ1"))
    assert passes('accessibleName: "Sample05_View-01_REV-D.jpg"')
    assert not passes(f'accessibleName: "{value}"')
    assert not passes(f'apiKey: "{value}.jpg"')
    assert not passes(f'accessibleName: "token={value}/x.jpg"')
