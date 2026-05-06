"""skill 系统测试 · 加载 / 拍平 / discover · v0.2 acceptance#3f."""
from __future__ import annotations
from pathlib import Path

import pytest

from akong_agent_base import Skill, discover_skills, load_skill_from_dir, combine_skills
from akong_agent_base.skill import _parse_frontmatter


def test_parse_frontmatter_basic():
    fm, body = _parse_frontmatter("---\nname: foo\ndescription: bar baz\n---\nhello body")
    assert fm == {"name": "foo", "description": "bar baz"}
    assert body == "hello body"


def test_parse_frontmatter_no_frontmatter():
    fm, body = _parse_frontmatter("hello world")
    assert fm == {}
    assert body == "hello world"


def _make_skill(root: Path, name: str, *, with_prompt: bool = True, with_tools: bool = True) -> Path:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {name} skill desc\n---\nbody",
        encoding="utf-8",
    )
    if with_prompt:
        (d / "prompt.md").write_text(f"{name} 规则: 不要乱搞", encoding="utf-8")
    if with_tools:
        (d / "tools.py").write_text(
            f"""
TOOLS = [
    {{"type": "function", "function": {{"name": "{name}_action", "description": "do {name}",
       "parameters": {{"type": "object", "properties": {{}}}}}}}},
]
def _impl(args, user_id):
    return {{"ok": True, "skill": "{name}", "user": user_id}}
TOOL_IMPLS = {{"{name}_action": _impl}}
""",
            encoding="utf-8",
        )
    return d


def test_load_skill_from_dir(tmp_path: Path):
    d = _make_skill(tmp_path, "alpha")
    s = load_skill_from_dir(d)
    assert s.name == "alpha"
    assert s.description == "alpha skill desc"
    assert "alpha 规则" in s.prompt
    assert len(s.tools) == 1
    assert s.tools[0]["function"]["name"] == "alpha_action"
    assert "alpha_action" in s.tool_impls
    # impl 可调
    r = s.tool_impls["alpha_action"]({}, "user-12345678")
    assert r == {"ok": True, "skill": "alpha", "user": "user-12345678"}


def test_load_skill_missing_optional_files(tmp_path: Path):
    d = _make_skill(tmp_path, "minimal", with_prompt=False, with_tools=False)
    s = load_skill_from_dir(d)
    assert s.name == "minimal"
    assert s.prompt == ""
    assert s.tools == []
    assert s.tool_impls == {}


def test_load_skill_missing_skill_md(tmp_path: Path):
    d = tmp_path / "broken"
    d.mkdir()
    with pytest.raises(FileNotFoundError):
        load_skill_from_dir(d)


def test_discover_skills(tmp_path: Path):
    _make_skill(tmp_path, "alpha")
    _make_skill(tmp_path, "beta")
    # 不含 SKILL.md 的目录被跳过
    (tmp_path / "junk").mkdir()
    (tmp_path / "junk" / "random.txt").write_text("ignored")

    skills = discover_skills(tmp_path)
    names = {s.name for s in skills}
    assert names == {"alpha", "beta"}


def test_discover_skills_empty_dir(tmp_path: Path):
    skills = discover_skills(tmp_path / "noexist")
    assert skills == []


def test_combine_skills(tmp_path: Path):
    _make_skill(tmp_path, "alpha")
    _make_skill(tmp_path, "beta")
    skills = discover_skills(tmp_path)
    tools, impls, combined_prompt = combine_skills(skills)
    assert len(tools) == 2
    assert {"alpha_action", "beta_action"} == set(impls.keys())
    assert "### Skill: alpha" in combined_prompt
    assert "### Skill: beta" in combined_prompt
    assert "alpha 规则" in combined_prompt
    assert "beta 规则" in combined_prompt
