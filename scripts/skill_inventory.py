#!/usr/bin/env python3
"""Inspect one local kit skill directory. No Git index, cache or agent required."""
import argparse
import re
from pathlib import Path

LINK = re.compile(r'\]\(([^\s)#?]+\.md)(?:[?#][^)]*)?\)', re.I)
FIELDS = {"name", "description", "disable-model-invocation"}


def metadata(text):
    """Read the kit's single-line fields, without evaluating YAML tags."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("missing or incomplete frontmatter")
    values = {}
    for line in lines[1:lines.index("---", 1)]:
        key, sep, value = line.partition(":")
        if not sep or key not in FIELDS:
            continue
        if key in values:
            raise ValueError(f"duplicate field {key}")
        value = value.strip()
        if len(value) > 1 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1].strip()
        if not value or value in (">", "|", ">-", "|-"):
            raise ValueError(f"expected single-line {key}")
        values[key] = value
    for key in ("name", "description"):
        if key not in values:
            raise ValueError(f"missing {key}")
    mode = values.get("disable-model-invocation", "false")
    if mode not in ("true", "false"):
        raise ValueError("invalid disable-model-invocation")
    return values["name"], values["description"], mode == "true"


def inventory(root):
    errors, warnings, names, triggers = [], [], {}, {}
    count = 0
    for folder in sorted(root.iterdir()):
        if folder.is_symlink():
            errors.append(f"{folder.name}: symlink in skill root, skipped")
            continue
        if not folder.is_dir():
            continue
        entry = folder / "SKILL.md"
        label = f"{folder.name}/SKILL.md"
        if entry.is_symlink() or not entry.is_file():
            errors.append(f"{label}: missing regular entry or symlink")
            continue
        try:
            text = entry.read_text(encoding="utf-8")
            name, description, manual = metadata(text)
        except (OSError, ValueError) as exc:
            errors.append(f"{label}: {exc}")
            continue
        count += 1
        print(f"{folder.name}\t{'explicit' if manual else 'automatic'}\t{description}")
        if name != folder.name:
            errors.append(f"{label}: directory mismatch for {name}")
        if name in names:
            errors.append(f"{label}: duplicate name {name} with {names[name]}")
        names[name] = label
        trigger = " ".join(description.casefold().split())
        if trigger in triggers:
            warnings.append(f"{label}: same description as {triggers[trigger]}")
        triggers[trigger] = label
        for link in LINK.findall(text):
            if re.match(r"^[a-zA-Z][\w+.-]*:|^//", link):
                continue
            try:
                path = (folder / link).resolve()
                if root not in path.parents:
                    errors.append(f"{label}: {link} outside root")
                elif not path.is_file():
                    errors.append(f"{label}: missing {link}")
            except (OSError, RuntimeError) as exc:
                errors.append(f"{label}: {link} cannot resolve ({exc})")
    if not count:
        errors.append("no readable skills")
    for warning in warnings:
        print("WARN", warning)
    for error in errors:
        print("FAIL", error)
    print(f"{count} skills, {len(errors)} errors, {len(warnings)} warnings")
    return int(bool(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="skills or .agents/skills")
    args = parser.parse_args()
    try:
        return inventory(args.root.resolve(strict=True))
    except (OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
