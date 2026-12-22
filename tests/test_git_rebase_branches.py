"""Test git_rebase_branches."""

import subprocess

import pytest

import git_rebase_branches


def test_main_version():
    """Test --version."""
    with pytest.raises(SystemExit) as excinfo:
        git_rebase_branches.main(["--version"])
    assert excinfo.value.code == 0


def branch_commit():
    """Get a mapping of branches to commits."""
    result = subprocess.run(
        [
            "git",
            "for-each-ref",
            "--format=%(refname:short) %(objectname)",
            "refs/heads",
        ],
        capture_output=True,
        check=True,
        encoding="utf-8",
    )
    return {
        branch: commit
        for line in result.stdout.splitlines()
        for branch, _, commit in [line.partition(" ")]
    }


@pytest.mark.parametrize("detached", [False, True])
def test_git_rebase_branches(tmp_path, monkeypatch, detached):
    """Test a basic example."""
    base_ref = "main"
    branch_no_contains = "init"
    branch_contains = "latest"

    monkeypatch.chdir(tmp_path)
    commit_opts = ["--allow-empty"]
    commands = [
        ["init", "-b", base_ref],
        ["config", "commit.gpgsign", "false"],
        ["config", "user.name", "Coder Joe"],
        ["config", "user.email", "Coder@Joe.com"],
        ["commit"] + commit_opts + ["-m", "Initial Commit"],
        ["branch", branch_no_contains],
        ["commit"] + commit_opts + ["-m", "New Commit on main"],
        ["branch", branch_contains],
    ]
    if detached:
        commands.append(["switch", "-d", branch_no_contains])
    for git_command in commands:
        subprocess.run(["git"] + git_command, check=True)

    commit = git_rebase_branches.ref_commit(base_ref)
    target_state = {
        base_ref: commit,
        branch_no_contains: commit,
        branch_contains: commit,
    }
    assert branch_commit() != target_state

    with pytest.raises(SystemExit) as excinfo:
        git_rebase_branches.main([base_ref])
    assert excinfo.value.code == 0

    assert branch_commit() == target_state


def _fake_stash_run(list_outputs):
    """Build a fake subprocess.run that replays git stash list output."""
    outputs = iter(list_outputs)

    def fake_run(command, **kwargs):
        if command[:3] == ["git", "stash", "push"]:
            return subprocess.CompletedProcess(command, 1)
        if command == ["git", "stash", "list"]:
            return subprocess.CompletedProcess(command, 0, stdout=next(outputs))
        return subprocess.CompletedProcess(command, 0)

    return fake_run


def test_stash_failure_with_saved_stash_continues(monkeypatch):
    """A stash push that saved a stash but exited non-zero does not abort."""
    fake_run = _fake_stash_run(["", "stash@{0}: WIP on main\n"])
    monkeypatch.setattr(git_rebase_branches.subprocess, "run", fake_run)

    assert git_rebase_branches.stash_changes() is True


def test_stash_failure_without_saved_stash_exits(monkeypatch, capsys):
    """A stash push that saved nothing exits cleanly instead of a traceback."""
    fake_run = _fake_stash_run(["", ""])
    monkeypatch.setattr(git_rebase_branches.subprocess, "run", fake_run)

    with pytest.raises(SystemExit) as excinfo:
        git_rebase_branches.stash_changes()
    assert excinfo.value.code == 1
    assert "git stash failed" in capsys.readouterr().err
