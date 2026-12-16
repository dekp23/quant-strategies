"""The documents must match the code: names, counts, flags and file paths."""
import functools
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(ROOT.glob("skills/*/SKILL.md")) + sorted(ROOT.glob("strategies/*/SKILL.md")) + sorted(ROOT.glob("bots/*/SKILL.md"))
IDS = [p.parent.name for p in SKILLS]
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_skill_is_in_the_manifest_and_in_agents_md():
    m = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"][0]
    disk = {f"./{p.parent.relative_to(ROOT).as_posix()}" for p in SKILLS}
    assert set(m["skills"]) == disk
    rows = set(re.findall(r"^\| [\w-]+ \| (\S+)/SKILL\.md \|", AGENTS, re.M))
    assert rows == {d[2:] for d in disk}
    assert m["description"].startswith(f"{len(disk)} skills")
    assert f"All {len(disk)} skills" in AGENTS


@pytest.mark.parametrize("p", SKILLS, ids=IDS)
def test_frontmatter(p):
    s = p.read_text(encoding="utf-8")
    fm = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", s)
    assert fm and fm.group(1) == p.parent.name
    assert "Use when" in fm.group(2) and len(fm.group(2)) <= 1024
    # an unquoted ": " or " #" is not valid in a one-line YAML value, and strict readers then drop the skill
    assert ": " not in fm.group(2) and " #" not in fm.group(2)


@pytest.mark.parametrize("p", [p for p in SKILLS if "skills" not in p.parts[-3]], ids=[p.parent.name for p in SKILLS if "skills" not in p.parts[-3]])
def test_flags_in_the_skill_exist_and_commands_point_to_files(p):
    s = p.read_text(encoding="utf-8")
    own = next(p.parent / n for n in ("strategy.py", "run.py", "bot.py") if (p.parent / n).exists())
    other = {ln: ROOT / m.group(1) for ln in s.splitlines() if (m := re.match(r"python (\S+\.py)", ln))}
    for line in s.splitlines():             # a command is checked against its own script, the text against this skill's
        for flag in re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", line):
            assert flag in helptext(other.get(line, own)), flag
    assert "${CLAUDE_PLUGIN_ROOT}" in s
    for path in re.findall(r"^python (\S+\.py)", s, re.M):
        assert (ROOT / path).is_file(), path


@functools.lru_cache(None)
def helptext(script):
    ask = lambda *a: subprocess.run([sys.executable, str(script), *a, "--help"], capture_output=True, text=True, check=True).stdout
    top = ask()
    subs = re.search(r"\{([a-z,]+)\} \.\.\.", top)
    return top + "".join(ask(c) for c in (subs.group(1).split(",") if subs else []))


def test_counts():
    n = {k: len(list(ROOT.glob(f"{k}/*/SKILL.md"))) for k in ("skills", "strategies", "bots")}
    tools = ("futures-sizing", "idea-lab", "paper-book", "paper-journal")
    strategies = n["strategies"] - len(tools)
    for text in (README, AGENTS, (ROOT / ".claude-plugin/marketplace.json").read_text()):
        assert f"{strategies} " in text and f"{n['bots']} " in text
        for k in re.findall(r"(\d+) (?:data )?bots", text):
            assert int(k) == n["bots"]
        for k in re.findall(r"(\d+) (?:published )?strateg(?:y|ies)", text):
            assert int(k) == strategies
    for p in SKILLS:
        assert p.parent.relative_to(ROOT).as_posix() + "/SKILL.md" in README or p.parts[-3] == "skills"


def test_links_in_the_readme_exist():
    for link in re.findall(r"\]\((?!http)([^)#]+)\)", README):
        assert (ROOT / link).exists(), link
