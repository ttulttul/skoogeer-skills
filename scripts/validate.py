#!/usr/bin/env python3
"""Validate manifests, skills, links, and repository hygiene for skoogeer-skills."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
FORBIDDEN_TRACKED_RE = re.compile(r"(^|/)\.env(\..+)?$|\.(key|pem|p12|pfx)$")
ALLOWED_ENV_EXAMPLES = {".env.example", ".env.sample"}

MAX_NAME_LEN = 64
MAX_DESC_LEN = 1024
MAX_BODY_LINES = 500
MAX_BODY_BYTES = 24_000


def check_relative_links(md_path: pathlib.Path, text: str, errors: list[str]) -> None:
    # Strip fenced code blocks so example paths inside ``` blocks are not treated as links.
    stripped = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    for match in MD_LINK_RE.finditer(stripped):
        raw_target = match.group(1).strip().split()[0]
        if (
            not raw_target
            or raw_target.startswith(("#", "http://", "https://", "mailto:"))
            or "://" in raw_target
        ):
            continue
        target_path = raw_target.split("#", 1)[0].split("?", 1)[0]
        if not target_path:
            continue
        resolved = (md_path.parent / target_path).resolve()
        if not resolved.exists():
            errors.append(
                f"{md_path.relative_to(ROOT)}: broken relative link '{raw_target}'"
            )


def validate_manifests(errors: list[str]) -> None:
    plugin_path = ROOT / ".claude-plugin/plugin.json"
    marketplace_path = ROOT / ".claude-plugin/marketplace.json"

    for path in (plugin_path, marketplace_path):
        if not path.is_file():
            errors.append(f"Missing required manifest: {path.relative_to(ROOT)}")

    if plugin_path.is_file():
        try:
            plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f".claude-plugin/plugin.json: invalid JSON: {exc}")
        else:
            for field in ("name", "description", "version", "author"):
                if not plugin.get(field):
                    errors.append(f".claude-plugin/plugin.json: missing '{field}'")

    if marketplace_path.is_file():
        try:
            marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f".claude-plugin/marketplace.json: invalid JSON: {exc}")
        else:
            for field in ("name", "description", "owner", "plugins"):
                if not marketplace.get(field):
                    errors.append(
                        f".claude-plugin/marketplace.json: missing '{field}'"
                    )
            plugins = marketplace.get("plugins", [])
            if not isinstance(plugins, list) or not plugins:
                errors.append(
                    ".claude-plugin/marketplace.json: 'plugins' must be a non-empty list"
                )
            else:
                for idx, entry in enumerate(plugins):
                    source = entry.get("source")
                    if isinstance(source, str) and source.startswith("./"):
                        if not (ROOT / source).exists():
                            errors.append(
                                f".claude-plugin/marketplace.json: plugins[{idx}].source '{source}' does not exist"
                            )


def validate_skills(readme_text: str, errors: list[str]) -> int:
    skills_root = ROOT / "skills"
    if not skills_root.is_dir():
        errors.append("Missing skills/ directory")
        return 0

    skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir())
    if not skill_dirs:
        errors.append("No skill directories found under skills/")
        return 0

    for skill_dir in skill_dirs:
        rel_dir = skill_dir.relative_to(ROOT)
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"{rel_dir}: missing SKILL.md")
            continue

        content = skill_md.read_text(encoding="utf-8")
        if not content.startswith("---\n"):
            errors.append(f"{rel_dir}/SKILL.md: missing YAML frontmatter")
            continue

        parts = content.split("---", 2)
        if len(parts) < 3:
            errors.append(f"{rel_dir}/SKILL.md: unterminated YAML frontmatter")
            continue

        try:
            frontmatter = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            errors.append(f"{rel_dir}/SKILL.md: invalid YAML frontmatter: {exc}")
            continue

        if not isinstance(frontmatter, dict):
            errors.append(f"{rel_dir}/SKILL.md: frontmatter must be a mapping")
            continue

        name = frontmatter.get("name")
        description = frontmatter.get("description")

        if not isinstance(name, str) or not name.strip():
            errors.append(f"{rel_dir}/SKILL.md: missing non-empty 'name'")
        else:
            if name != skill_dir.name:
                errors.append(
                    f"{rel_dir}/SKILL.md: frontmatter name '{name}' does not match directory '{skill_dir.name}'"
                )
            if not SKILL_NAME_RE.match(name) or len(name) > MAX_NAME_LEN:
                errors.append(
                    f"{rel_dir}/SKILL.md: invalid skill name '{name}' (must be lowercase hyphenated, <= {MAX_NAME_LEN} chars)"
                )

        if not isinstance(description, str) or not description.strip():
            errors.append(f"{rel_dir}/SKILL.md: missing non-empty 'description'")
        elif len(description) > MAX_DESC_LEN:
            errors.append(
                f"{rel_dir}/SKILL.md: description exceeds {MAX_DESC_LEN} chars ({len(description)})"
            )

        body = parts[2].lstrip("\n")
        if not body.strip():
            errors.append(f"{rel_dir}/SKILL.md: body is empty")
        body_lines = len(body.splitlines())
        body_bytes = len(body.encode("utf-8"))
        if body_lines > MAX_BODY_LINES:
            errors.append(
                f"{rel_dir}/SKILL.md: body has {body_lines} lines (max {MAX_BODY_LINES})"
            )
        if body_bytes > MAX_BODY_BYTES:
            errors.append(
                f"{rel_dir}/SKILL.md: body is {body_bytes} bytes (max {MAX_BODY_BYTES})"
            )

        check_relative_links(skill_md, body, errors)

        expected_readme_link = f"skills/{skill_dir.name}/SKILL.md"
        if expected_readme_link not in readme_text:
            errors.append(
                f"README.md: missing link to {expected_readme_link}"
            )

        openai_yaml = skill_dir / "agents/openai.yaml"
        if openai_yaml.is_file():
            try:
                meta = yaml.safe_load(openai_yaml.read_text(encoding="utf-8"))
            except yaml.YAMLError as exc:
                errors.append(f"{rel_dir}/agents/openai.yaml: invalid YAML: {exc}")
            else:
                if not isinstance(meta, dict):
                    errors.append(
                        f"{rel_dir}/agents/openai.yaml: root must be a mapping"
                    )
                    continue
                interface = meta.get("interface", {})
                if not isinstance(interface, dict):
                    errors.append(
                        f"{rel_dir}/agents/openai.yaml: 'interface' must be a mapping"
                    )
                else:
                    for key in ("display_name", "short_description", "default_prompt"):
                        if not isinstance(interface.get(key), str) or not interface[key].strip():
                            errors.append(
                                f"{rel_dir}/agents/openai.yaml: missing interface.{key}"
                            )
                if frontmatter.get("disable-model-invocation") is True:
                    policy = meta.get("policy", {})
                    if not isinstance(policy, dict) or policy.get("allow_implicit_invocation") is not False:
                        errors.append(
                            f"{rel_dir}/agents/openai.yaml: policy.allow_implicit_invocation must be false when disable-model-invocation is true"
                        )

    return len(skill_dirs)


def validate_workflows(errors: list[str]) -> None:
    workflows_dir = ROOT / ".github/workflows"
    if not workflows_dir.is_dir():
        return
    for wf in sorted(workflows_dir.glob("*.y*ml")):
        try:
            data = yaml.safe_load(wf.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{wf.relative_to(ROOT)}: invalid YAML: {exc}")
        else:
            if not isinstance(data, dict) or "jobs" not in data:
                errors.append(f"{wf.relative_to(ROOT)}: missing 'jobs' key")


def validate_repo_hygiene(errors: list[str]) -> None:
    license_path = ROOT / "LICENSE"
    if not license_path.is_file() or not license_path.read_text(encoding="utf-8").strip():
        errors.append("Missing or empty LICENSE file")

    result = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        for tracked in result.stdout.splitlines():
            name = pathlib.Path(tracked).name
            if name in ALLOWED_ENV_EXAMPLES:
                continue
            if FORBIDDEN_TRACKED_RE.search(tracked):
                errors.append(f"Potentially sensitive file tracked in git: {tracked}")


def main() -> int:
    errors: list[str] = []

    readme_path = ROOT / "README.md"
    readme_text = ""
    if not readme_path.is_file():
        errors.append("Missing README.md")
    else:
        readme_text = readme_path.read_text(encoding="utf-8")
        check_relative_links(readme_path, readme_text, errors)

    validate_manifests(errors)
    skill_count = validate_skills(readme_text, errors)
    validate_workflows(errors)
    validate_repo_hygiene(errors)

    if errors:
        print("Validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"Validation passed ({skill_count} skill(s) checked).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
