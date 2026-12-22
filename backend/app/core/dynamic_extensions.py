"""Dynamic Skills, Rules & Hooks loader from Markdown files with YAML-like frontmatter.

Allows extending AI Workroom without editing Python or JS:
- `~/.workroom/skills/*.md`
- `~/.workroom/rules/*.md`
- `<repo>/config/workroom_extensions/{skills,rules}/*.md`
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_DEFAULT_REPO_EXT = Path(__file__).resolve().parents[3] / "config" / "workroom_extensions"
_DEFAULT_HOME_EXT = Path.home() / ".workroom"


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    m = _FRONTMATTER_RE.match(text or "")
    if not m:
        return {}, (text or "").strip()
    meta: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip().lower()
        v = v.strip().strip('"').strip("'")
        if k == "triggers":
            meta[k] = [t.strip() for t in v.strip("[]").split(",") if t.strip()]
        else:
            meta[k] = v
    body = text[m.end() :].strip()
    return meta, body


def _scan_dir(base: Path, kind: str) -> list[dict[str, Any]]:
    target = base / kind
    if not target.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(target.glob("*.md")):
        try:
            raw = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        meta, body = _parse_frontmatter(raw)
        name = meta.get("name") or p.stem
        out.append(
            {
                "id": f"{kind[:-1]}:{p.stem}",
                "kind": kind[:-1],
                "name": name,
                "description": meta.get("description") or (body.splitlines()[0][:120] if body else ""),
                "slash": meta.get("slash") or f"/{p.stem.lower().replace(' ', '-')}",
                "triggers": meta.get("triggers") or [],
                "body": body[:6000],
                "source_path": str(p),
                "scope": "global" if str(base) == str(_DEFAULT_HOME_EXT) else "workspace",
            }
        )
    return out


def list_extensions(
    *,
    home_dir: Path | None = None,
    repo_dir: Path | None = None,
) -> dict[str, list[dict[str, Any]]]:
    h = home_dir or _DEFAULT_HOME_EXT
    r = repo_dir or _DEFAULT_REPO_EXT
    skills = _scan_dir(r, "skills") + _scan_dir(h, "skills")
    rules = _scan_dir(r, "rules") + _scan_dir(h, "rules")
    return {"skills": skills, "rules": rules}


def match_extensions_for_prompt(
    prompt: str,
    *,
    home_dir: Path | None = None,
    repo_dir: Path | None = None,
) -> dict[str, Any]:
    text = (prompt or "").strip().lower()
    exts = list_extensions(home_dir=home_dir, repo_dir=repo_dir)
    matched_skills = []
    for s in exts["skills"]:
        slash = (s.get("slash") or "").lower()
        triggers = [t.lower() for t in s.get("triggers", [])]
        if (slash and slash in text) or any(t and t in text for t in triggers):
            matched_skills.append(s)
    # All rules are always active when present
    active_rules = exts["rules"]
    context_blocks = []
    if active_rules:
        context_blocks.append(
            "[Active Workspace Rules]\n" + "\n".join(f"- {r['name']}: {r['body'][:600]}" for r in active_rules)
        )
    if matched_skills:
        context_blocks.append(
            "[Triggered Dynamic Skills]\n"
            + "\n\n".join(f"### {s['name']}\n{s['body'][:1500]}" for s in matched_skills)
        )
    return {
        "matched_skills": [s["name"] for s in matched_skills],
        "active_rules": [r["name"] for r in active_rules],
        "injected_context": "\n\n".join(context_blocks),
    }


def save_extension(
    kind: str,
    slug: str,
    name: str,
    description: str,
    body: str,
    *,
    slash: str = "",
    triggers: list[str] | None = None,
    repo_dir: Path | None = None,
) -> dict[str, Any]:
    if kind not in ("skill", "rule"):
        raise ValueError("kind must be 'skill' or 'rule'")
    safe_slug = re.sub(r"[^a-zA-Z0-9_\-]", "-", slug.strip().lower()).strip("-") or "custom"
    base = (repo_dir or _DEFAULT_REPO_EXT) / f"{kind}s"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{safe_slug}.md"
    trig_str = ", ".join(triggers or [])
    content = (
        "---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        + (f"slash: {slash or '/' + safe_slug}\n" if kind == "skill" else "")
        + (f"triggers: [{trig_str}]\n" if trig_str else "")
        + "---\n\n"
        + body.strip()
        + "\n"
    )
    path.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(path), "id": f"{kind}:{safe_slug}"}
