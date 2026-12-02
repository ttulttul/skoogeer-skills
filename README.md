# Skoogeer Skills

Personal AI skills for development and workflow automation, compatible with the Agent Skills standard, Claude Code, Codex, and other agent harnesses.

## Skills

- [watch-and-merge](skills/watch-and-merge/SKILL.md): Pushes finished session changes as one or more pull requests across repositories, fixes failing CI (up to three attempts), watches up to 15 minutes for and addresses new review comments, and merges the PRs in dependency order.

## Installation

### Using `skills` CLI (Claude Code, Codex, Cursor, Gemini CLI, etc.)

```bash
npx skills add ttulttul/skoogeer-skills
```

### Using Claude Code plugin marketplace

```
/plugin marketplace add ttulttul/skoogeer-skills
/plugin install skoogeer-skills@skoogeer-skills
```

### Manual installation

Copy or symlink any skill directory under `skills/` into your agent's skills directory (for example, `~/.agents/skills/`, `~/.claude/skills/`, or `~/.codex/skills/`):

```bash
ln -s /path/to/skoogeer-skills/skills/watch-and-merge ~/.agents/skills/watch-and-merge
```

Keep each skill directory intact so its `SKILL.md`, `agents/openai.yaml`, and any supporting `references/` or `scripts/` remain together.

## Repository layout

```text
.
├── .claude-plugin/
│   ├── marketplace.json   # Claude Code plugin marketplace manifest
│   └── plugin.json        # Plugin metadata (discovers skills/)
└── skills/
    └── <skill-name>/
        ├── SKILL.md       # Skill instructions and YAML frontmatter
        └── agents/
            └── openai.yaml
```

To add a new skill, create `skills/<skill-name>/SKILL.md` (plus `agents/openai.yaml` and optional `references/` or `scripts/` directories) and add it to the list above.

## Validation

Run the repository validator locally (also enforced by CI on pull requests to `main`):

```bash
python3 scripts/validate.py
```

## License

[MIT](LICENSE)
