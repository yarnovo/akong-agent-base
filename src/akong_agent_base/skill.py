"""Skill 系统 · agent 能力的可插拔积木 (老板 5-7 拍 · 跟"积木 → SaaS"路线一致)。

一个 skill = 一个文件夹:
    skill_dir/
      SKILL.md       # frontmatter: name + description (给 LLM 看 · 用于 trigger 判断)
      prompt.md      # 注入到 system prompt 的指令 (skill 自带规则 · 例"永远不自动发信")
      tools.py       # 必须 export 模块级 TOOLS (list[dict]) + TOOL_IMPLS (dict[str, callable])

agent 启动:
    skills = discover_skills(Path("./skills"))
    runner = LLMRunner(skills=skills, system_prompt_loader=...)
LLMRunner 拍平所有 skill 的 tools / impls / prompt 一次性给 LLM (eager mode v0.2)。
v0.3 可改 lazy mode (LLM 用 use_skill meta-tool 按需加载 · 省 context)。
"""
from __future__ import annotations
import importlib.util
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class Skill:
    name: str
    description: str
    prompt: str
    tools: list[dict] = field(default_factory=list)
    tool_impls: dict[str, Callable[[dict, str], dict]] = field(default_factory=dict)


_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """简单 YAML frontmatter 解析 (只支持 key: value 单行 · 不引第三方依赖)."""
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fm_block, body = m.group(1), m.group(2)
    fm: dict = {}
    for line in fm_block.split("\n"):
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip()
    return fm, body


def load_skill_from_dir(skill_dir: Path) -> Skill:
    """按 convention 从目录加载 skill。

    必需:
      SKILL.md (含 frontmatter: name + description)
    可选:
      prompt.md (skill 自带 system 注入)
      tools.py (export TOOLS + TOOL_IMPLS)
    """
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        raise FileNotFoundError(f"{skill_dir} 缺 SKILL.md")
    fm, _body = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
    name = fm.get("name") or skill_dir.name
    description = fm.get("description", "")

    prompt_path = skill_dir / "prompt.md"
    prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

    tools: list[dict] = []
    tool_impls: dict[str, Callable] = {}
    tools_py = skill_dir / "tools.py"
    if tools_py.exists():
        spec = importlib.util.spec_from_file_location(f"_skill_{name}_tools", tools_py)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            tools = list(getattr(mod, "TOOLS", []))
            tool_impls = dict(getattr(mod, "TOOL_IMPLS", {}))

    return Skill(name=name, description=description, prompt=prompt, tools=tools, tool_impls=tool_impls)


def discover_skills(skills_root: Path) -> list[Skill]:
    """扫 skills_root/ · 每个含 SKILL.md 的子目录加载成 Skill · 返 list."""
    if not skills_root.exists():
        return []
    out: list[Skill] = []
    for sub in sorted(skills_root.iterdir()):
        if sub.is_dir() and (sub / "SKILL.md").exists():
            out.append(load_skill_from_dir(sub))
    return out


def combine_skills(skills: list[Skill]) -> tuple[list[dict], dict[str, Callable], str]:
    """把多个 skill 拍平成 (tools, tool_impls, combined_prompt)。

    冲突处理:
    - tool name 冲突 → 后注册的覆盖前面 (warn)
    - prompt 拼接顺序 = skill 列表顺序
    """
    all_tools: list[dict] = []
    all_impls: dict[str, Callable] = {}
    prompt_parts: list[str] = []
    for s in skills:
        all_tools.extend(s.tools)
        for n, impl in s.tool_impls.items():
            if n in all_impls:
                print(f"[skill] WARN: tool '{n}' 重复定义 · skill={s.name} 覆盖前面")
            all_impls[n] = impl
        if s.prompt.strip():
            prompt_parts.append(f"### Skill: {s.name}\n{s.prompt.strip()}")
    combined_prompt = "\n\n".join(prompt_parts)
    return all_tools, all_impls, combined_prompt
