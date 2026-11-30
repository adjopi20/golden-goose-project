"""Install the reviewed production-only agent rule for the current operator."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
from datetime import datetime, timezone


START = "<!-- golden-goose-production-boundary:start -->"
END = "<!-- golden-goose-production-boundary:end -->"


def selected_file(codex_home: Path) -> Path:
    """An existing override has precedence over AGENTS.md in this profile."""
    override = codex_home / "AGENTS.override.md"
    return override if override.is_file() else codex_home / "AGENTS.md"


def reviewed_rule(source: Path, expected_sha256: str) -> str:
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Reviewed production boundary digest differs")
    document = raw.decode("utf-8").replace("\r\n", "\n")
    fence = "```markdown\n"
    if document.count(fence) != 1:
        raise ValueError("Expected one fenced production boundary")
    remainder = document.split(fence, 1)[1]
    if "\n```" not in remainder:
        raise ValueError("Expected closing production boundary fence")
    rule = remainder.split("\n```", 1)[0].strip()
    if "The laptop is the sole upstream." not in rule:
        raise ValueError("Incomplete production boundary")
    return rule


def install(codex_home: Path, source: Path, expected_sha256: str) -> tuple[Path, Path | None]:
    codex_home = codex_home.resolve()
    if not codex_home.is_dir():
        raise ValueError("CODEX_HOME does not exist")
    target = selected_file(codex_home)
    if target.is_symlink():
        raise ValueError("Instruction target must not be a symlink")
    rule = reviewed_rule(source, expected_sha256)
    block = f"{START}\n{rule}\n{END}"
    previous = target.read_text(encoding="utf-8") if target.exists() else ""
    if previous.count(START) != previous.count(END) or previous.count(START) > 1:
        raise ValueError("Ambiguous existing production boundary")
    if START in previous:
        before, remainder = previous.split(START, 1)
        _, after = remainder.split(END, 1)
        updated = before + block + after
    else:
        updated = block + "\n\n" + previous
    if updated == previous:
        return target, None
    backup = None
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = target.with_name(f"{target.name}.backup-{stamp}")
        shutil.copy2(target, backup)
    target.write_text(updated, encoding="utf-8")
    return target, backup


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    target, backup = install(home, args.source, args.sha256)
    print(f"profile={home.resolve()} target={target} backup={backup or 'unchanged'}")


if __name__ == "__main__":
    main()
