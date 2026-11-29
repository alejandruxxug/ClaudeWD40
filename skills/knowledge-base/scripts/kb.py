#!/usr/bin/env python3
"""kb: a repo's knowledge base, kept as small files and checked like code.

Standard library only, so it runs anywhere `python3` does.

    kb init [--profile solo|team] [--docs DIR]
    kb new <type> "<title>" [--relates ID,ID] [--category C] [--severity S] [--who NAME]
    kb check [--staged | --base REF] [--agent] [--strict]
    kb affected [--staged | --base REF]
    kb pending
    kb index
    kb release <version> [--date YYYY-MM-DD] [--dry-run]
    kb show <ID>
    kb adopt [--dry-run]                 add frontmatter to existing ADR / requirement files
    kb split <file> [--dry-run]          split a monolithic log into one file per entry
    kb hook                              Claude Code PreToolUse hook (reads JSON on stdin)
    kb install-git-hook                  run `kb check --staged` before every human commit
    kb self-test

Types: decision, requirement, finding, history, change, intake, spec, observed.
See ../SKILL.md and ../references/ for what each one is for.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL_DIR / "assets" / "templates"
CONFIG_NAMES = ("kb.config.yml", "docs/kb.config.yml", ".kb.yml")

STATUSES = {
    "decision": ["proposed", "accepted", "rejected", "superseded", "deprecated"],
    "requirement": ["provisional", "in-review", "agreed", "in-progress", "done", "blocked", "dropped"],
    "finding": ["open", "fixed", "verified", "wontfix", "duplicate"],
    "spec": ["draft", "approved", "built", "abandoned"],
}
REQUIRED = {
    "decision": ["id", "title", "status", "date"],
    "requirement": ["id", "title", "status", "priority", "date"],
    "finding": ["id", "title", "status", "severity", "date"],
    "spec": ["title", "status", "date"],
    "history": ["title", "date"],
    "change": ["category"],
    "intake": ["title", "date", "source"],
    "observed": ["title", "covers", "last_verified"],
    "guide": ["title"],
}
ID_TYPES = ("decision", "requirement", "finding")
SEVERITIES = ["high", "medium", "low"]
PRIORITIES = ["P0", "P1", "P2", "P3"]
CATEGORY_ORDER = ["breaking", "security", "added", "changed", "fixed", "removed"]
CATEGORY_TITLES = {"breaking": "Breaking", "security": "Security", "added": "Added",
                   "changed": "Changed", "fixed": "Fixed", "removed": "Removed"}
SKIP_NAMES = {"README.md", "index.md", "_TEMPLATE.md", "_template.md", ".gitkeep"}
INDEX_START, INDEX_END = "<!-- kb:index -->", "<!-- /kb:index -->"

PROFILES = {
    "solo": {
        "paths": {"decisions": "{docs}/decisions", "findings": "{docs}/findings",
                  "history": "{docs}/history", "changes": "{docs}/changes",
                  "specs": "{docs}/specs"},
        "rules": {"history_append_only": True, "intake_immutable": True,
                  "accepted_decisions_immutable": True, "agent_respects_human_owned": False},
    },
    "team": {
        "paths": {"decisions": "{docs}/decisions", "requirements": "{docs}/requirements",
                  "findings": "{docs}/findings", "history": "{docs}/history",
                  "changes": "{docs}/changes", "intake": "{docs}/intake", "specs": "{docs}/specs"},
        "rules": {"history_append_only": True, "intake_immutable": True,
                  "accepted_decisions_immutable": True, "agent_respects_human_owned": True},
    },
}
DEFAULT_PREFIXES = {"decision": "ADR", "requirement": "R", "finding": "F"}
DEFAULT_DIGITS = {"decision": 4, "requirement": 3, "finding": 3}
DEFAULT_HUMAN_OWNED = {
    "requirement": ["status", "priority", "## Scope", "## Acceptance criteria"],
    "decision": ["status"],
}
PATH_TYPE = {"decisions": "decision", "requirements": "requirement", "findings": "finding",
             "history": "history", "changes": "change", "intake": "intake", "specs": "spec"}


class KBError(Exception):
    pass


# --------------------------------------------------------------------------- YAML (subset)

def _strip_comment(s: str) -> str:
    q = None
    for i, ch in enumerate(s):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


def _split_commas(s: str) -> list[str]:
    out, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == ",":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    return [x.strip() for x in out]


def _scalar(v: str):
    v = v.strip()
    if v == "":
        return None
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return v[1:-1].replace("''", "'")
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in _split_commas(inner)] if inner else []
    low = v.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", v) and not (len(v) > 1 and v.startswith("0")):
        return int(v)
    return v


def _ind(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _parse_block(lines: list[str], i: int):
    ind = _ind(lines[i])
    if lines[i].strip().startswith("-"):
        out = []
        while i < len(lines) and _ind(lines[i]) == ind and lines[i].strip().startswith("-"):
            item = lines[i].strip()[1:].strip()
            i += 1
            if item == "" and i < len(lines) and _ind(lines[i]) > ind:
                sub, i = _parse_block(lines, i)
                out.append(sub)
            else:
                out.append(_scalar(item))
        return out, i
    out = {}
    while i < len(lines) and _ind(lines[i]) == ind:
        s = lines[i].strip()
        m = re.match(r"^(\"[^\"]*\"|'[^']*'|[^:]+?):(?:\s+(.*))?$", s)
        if not m:
            raise KBError(f"cannot parse YAML line: {s!r}")
        key = m.group(1).strip().strip("\"'")
        val = m.group(2)
        i += 1
        if val is None or val.strip() == "":
            if i < len(lines) and (_ind(lines[i]) > ind or
                                   (_ind(lines[i]) == ind and lines[i].strip().startswith("-"))):
                sub, i = _parse_block(lines, i)
                out[key] = sub
            else:
                out[key] = None
        else:
            out[key] = _scalar(val)
    return out, i


def parse_yaml(text: str):
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if "\t" in raw[: _ind(raw) + 1]:
            raise KBError("YAML indentation must use spaces")
        lines.append(_strip_comment(raw))
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return {}
    out, i = _parse_block(lines, 0)
    if i != len(lines):
        raise KBError(f"cannot parse YAML near: {lines[i].strip()!r}")
    return out


def yaml_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(yaml_value(x) for x in v) + "]"
    s = str(v)
    if (s == "" or ": " in s or " #" in s or s[0] in "[]{}\"'&*!|>%@`-#,?" or s.endswith(":")
            or s.lower() in ("yes", "no", "true", "false", "null", "~") or re.fullmatch(r"-?\d+", s)):
        return json.dumps(s, ensure_ascii=False)
    return s


def dump_frontmatter(fm: dict) -> str:
    return "---\n" + "".join(f"{k}: {yaml_value(v)}\n" for k, v in fm.items()) + "---\n"


def split_frontmatter(text: str):
    """Return (frontmatter dict or None, body, raw frontmatter text or None)."""
    if not (text.startswith("---\n") or text.startswith("---\r\n")):
        return None, text, None
    rest = text.split("\n", 1)[1]
    m = re.search(r"^---\s*$", rest, re.M)
    if not m:
        return None, text, None
    raw = rest[: m.start()]
    body = rest[m.end():].lstrip("\r\n")
    return parse_yaml(raw), body, raw


# --------------------------------------------------------------------------- git

def git(root: Path, *args: str, ok_fail: bool = False) -> str | None:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if p.returncode != 0:
        if ok_fail:
            return None
        raise KBError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def repo_root(start: Path) -> Path:
    out = git(start, "rev-parse", "--show-toplevel", ok_fail=True)
    return Path(out.strip()) if out else start


def has_head(root: Path) -> bool:
    return git(root, "rev-parse", "--verify", "-q", "HEAD", ok_fail=True) is not None


def changed_files(root: Path, mode: str, base: str | None):
    """[(status, path)] relative to root. mode: staged | worktree | base."""
    if not has_head(root):
        if mode == "staged":
            out = git(root, "diff", "--cached", "--name-only", "--root", ok_fail=True)
            if out is None:
                out = git(root, "ls-files", "--cached") or ""
        else:
            out = git(root, "ls-files", "--cached", "--others", "--exclude-standard") or ""
        return [("A", p) for p in out.splitlines() if p]
    ref = base or "HEAD"
    args = ["diff", "--name-status", "--no-renames"]
    if mode == "staged":
        args.append("--cached")
    args.append(ref)
    res = []
    for line in (git(root, *args) or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            res.append((parts[0][0], parts[-1]))
    if mode != "staged":
        for p in (git(root, "ls-files", "--others", "--exclude-standard") or "").splitlines():
            if p:
                res.append(("A", p))
    return res


def old_text(root: Path, ref: str, path: str) -> str | None:
    return git(root, "show", f"{ref}:{path}", ok_fail=True)


def new_text(root: Path, mode: str, path: str) -> str | None:
    if mode == "staged":
        return git(root, "show", f":{path}", ok_fail=True)
    f = root / path
    return f.read_text(encoding="utf-8") if f.exists() else None


# --------------------------------------------------------------------------- config + docs

class Config:
    def __init__(self, root: Path, path: Path | None, data: dict):
        self.root, self.path, self.data = root, path, data
        self.profile = data.get("profile", "solo")
        if self.profile not in PROFILES:
            raise KBError(f"unknown profile {self.profile!r} (solo or team)")
        prof = PROFILES[self.profile]
        self.docs = data.get("docs", "docs")
        paths = {k: v.format(docs=self.docs) for k, v in prof["paths"].items()}
        paths.update(data.get("paths") or {})
        self.paths = {k: v for k, v in paths.items() if v}
        self.rules = dict(prof["rules"])
        self.rules.update(data.get("rules") or {})
        self.prefixes = dict(DEFAULT_PREFIXES)
        self.prefixes.update(data.get("prefixes") or {})
        self.digits = dict(DEFAULT_DIGITS)
        self.digits.update(data.get("id_digits") or {})
        self.human_owned = dict(DEFAULT_HUMAN_OWNED)
        self.human_owned.update(data.get("human_owned") or {})
        self.index = data.get("index", f"{self.docs}/README.md")
        self.changelog = data.get("changelog", "CHANGELOG.md")
        self.categories = data.get("change_categories") or CATEGORY_ORDER

    def dir_for(self, kind: str) -> Path | None:
        rel = self.paths.get(kind)
        return self.root / rel if rel else None

    def type_for_path(self, rel: str) -> str | None:
        best, best_len = None, -1
        for kind, p in self.paths.items():
            p = p.rstrip("/") + "/"
            if rel.startswith(p) and len(p) > best_len and kind in PATH_TYPE:
                best, best_len = PATH_TYPE[kind], len(p)
        return best


def load_config(start: Path | None = None) -> Config:
    root = repo_root(start or Path.cwd())
    for name in CONFIG_NAMES:
        p = root / name
        if p.exists():
            return Config(root, p, parse_yaml(p.read_text(encoding="utf-8")) or {})
    raise KBError(f"no kb config found in {root} (looked for {', '.join(CONFIG_NAMES)}); run `kb init`")


class Doc:
    def __init__(self, cfg: Config, path: Path, text: str | None = None):
        self.path = path
        self.rel = path.relative_to(cfg.root).as_posix()
        self.text = text if text is not None else path.read_text(encoding="utf-8")
        self.error = None
        try:
            self.fm, self.body, _ = split_frontmatter(self.text)
        except KBError as e:
            self.fm, self.body, self.error = None, self.text, str(e)
        self.dir_type = cfg.type_for_path(self.rel)
        self.type = (self.fm or {}).get("type") or self.dir_type

    def get(self, k, default=None):
        return (self.fm or {}).get(k, default)

    @property
    def id(self):
        return self.get("id")

    @property
    def title(self):
        return self.get("title") or self.path.stem


def iter_docs(cfg: Config) -> list[Doc]:
    seen, docs = set(), []
    roots = [cfg.root / cfg.docs] + [cfg.root / p for p in cfg.paths.values()]
    for r in roots:
        if not r.exists():
            continue
        for f in sorted(r.rglob("*.md")):
            if f in seen or f.name in SKIP_NAMES or any(part.startswith(".") for part in f.relative_to(cfg.root).parts):
                continue
            seen.add(f)
            d = Doc(cfg, f)
            if d.fm is not None or d.dir_type or d.error:
                docs.append(d)
    return docs


def today() -> str:
    return _dt.date.today().isoformat()


def slugify(s: str, n: int = 60) -> str:
    s = s.lower()
    s = (s.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o")
         .replace("ú", "u").replace("ñ", "n").replace("ü", "u"))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:n].rstrip("-") or "entry"


def git_user(root: Path) -> str:
    out = git(root, "config", "user.name", ok_fail=True)
    return (out or "").strip() or "unknown"


def glob_re(pattern: str):
    i, out = 0, ""
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif c == "*":
            out += "[^/]*"
            i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(c)
            i += 1
    if pattern.endswith("/"):
        out += ".*"
    return re.compile("^" + out + "$")


def covers_of(doc: Doc) -> list[str]:
    c = doc.get("covers") or []
    return [c] if isinstance(c, str) else [x for x in c if x]


def matches_any(path: str, globs: list[str]) -> bool:
    return any(glob_re(g).match(path) or path.startswith(g.rstrip("/") + "/") for g in globs)


# --------------------------------------------------------------------------- init / new

def cmd_init(args):
    root = repo_root(Path.cwd())
    profile = args.get("profile", "solo")
    docs = args.get("docs", "docs")
    if profile not in PROFILES:
        raise KBError("profile must be solo or team")
    created = []
    cfg_path = root / "kb.config.yml"
    if not any((root / n).exists() for n in CONFIG_NAMES):
        paths = PROFILES[profile]["paths"]
        lines = [
            "# Knowledge base config, read by the knowledge-base skill (scripts/kb.py).",
            f"profile: {profile}            # solo | team (team adds intake, human-owned fields, sign-off queue)",
            f"docs: {docs}",
            f"index: {docs}/README.md      # gets a generated section between kb:index markers",
            "changelog: CHANGELOG.md",
            "paths:",
        ] + [f"  {k}: {v.format(docs=docs)}" for k, v in paths.items()] + [
            "# prefixes: {decision: ADR, requirement: R, finding: F}",
            "# rules: {agent_respects_human_owned: true}",
        ]
        cfg_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        created.append(cfg_path)
    cfg = load_config(root)
    for kind in cfg.paths:
        d = cfg.dir_for(kind)
        if not d.exists():
            d.mkdir(parents=True)
            (d / ".gitkeep").write_text("", encoding="utf-8")
            created.append(d)
    idx = cfg.root / cfg.index
    if not idx.exists():
        idx.parent.mkdir(parents=True, exist_ok=True)
        idx.write_text(render_template("index", {"title": cfg.root.name}), encoding="utf-8")
        created.append(idx)
    cl = cfg.root / cfg.changelog
    if not cl.exists():
        cl.write_text(render_template("changelog", {}), encoding="utf-8")
        created.append(cl)
    cmd_index({}, quiet=True)
    for c in created:
        print(f"created {c.relative_to(root)}")
    if not created:
        print("already initialised; nothing created")


def render_template(name: str, values: dict) -> str:
    t = (TEMPLATES / f"{name}.md").read_text(encoding="utf-8")
    for k, v in values.items():
        t = t.replace("{{" + k + "}}", v if isinstance(v, str) else yaml_value(v))
    return t


def next_id(cfg: Config, kind: str) -> str:
    prefix, digits = cfg.prefixes[kind], int(cfg.digits[kind])
    n = 0
    pat = re.compile(rf"^{re.escape(prefix)}-(\d+)\b")
    for d in iter_docs(cfg):
        for cand in (d.id or "", d.path.name):
            m = pat.match(str(cand))
            if m:
                n = max(n, int(m.group(1)))
    return f"{prefix}-{n + 1:0{digits}d}"


def unique_path(p: Path) -> Path:
    if not p.exists():
        return p
    i = 2
    while True:
        q = p.with_name(f"{p.stem}-{i}{p.suffix}")
        if not q.exists():
            return q
        i += 1


def cmd_new(args):
    cfg = load_config()
    kind, title = args.get("_0"), args.get("_1")
    if not kind or not title:
        raise KBError('usage: kb new <type> "<title>"')
    if kind not in REQUIRED:
        raise KBError(f"unknown type {kind!r}; one of {', '.join(REQUIRED)}")
    relates = [x.strip() for x in (args.get("relates") or "").split(",") if x.strip()]
    vals = {"title": yaml_value(title), "raw_title": title, "date": today(),
            "who": yaml_value(args.get("who") or git_user(cfg.root)), "relates": yaml_value(relates)}
    if kind in ID_TYPES:
        dir_key = {"decision": "decisions", "requirement": "requirements", "finding": "findings"}[kind]
        d = cfg.dir_for(dir_key)
        if d is None:
            raise KBError(f"this knowledge base has no {dir_key} path (profile {cfg.profile}); add one under paths:")
        vals["id"] = next_id(cfg, kind)
        sev = args.get("severity", "medium")
        if kind == "finding" and sev not in SEVERITIES:
            raise KBError(f"severity must be one of {SEVERITIES}")
        vals["severity"] = sev
        vals["source"] = yaml_value(args.get("source") or "review")
        path = d / f"{vals['id']}-{slugify(title)}.md"
    elif kind == "history":
        path = cfg.dir_for("history") / f"{today()}-{slugify(title)}.md"
    elif kind == "change":
        cat = args.get("category")
        if cat not in cfg.categories:
            raise KBError(f"--category must be one of {', '.join(cfg.categories)}")
        vals["category"] = cat
        path = cfg.dir_for("changes") / f"{slugify(title)}.md"
    elif kind == "intake":
        if not cfg.dir_for("intake"):
            raise KBError("this knowledge base has no intake path; the solo profile does not use one")
        vals["source"] = yaml_value(args.get("source") or "unknown")
        path = cfg.dir_for("intake") / f"{today()}-{slugify(title)}.md"
    elif kind == "spec":
        path = cfg.dir_for("specs") / f"{today()}-{slugify(title)}.md"
    else:  # observed, guide
        path = cfg.root / cfg.docs / f"{slugify(title)}.md"
    path = unique_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_template(kind, vals), encoding="utf-8")
    print(path.relative_to(cfg.root).as_posix())


# --------------------------------------------------------------------------- check

class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")


def section(body: str, heading: str) -> str | None:
    """Text of a markdown section (heading line excluded) up to the next heading of equal or higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    name = heading.lstrip("#").strip().lower()
    lines = body.splitlines()
    start = None
    for i, ln in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", ln)
        if not m:
            continue
        if start is None:
            if len(m.group(1)) == level and m.group(2).strip().lower().startswith(name):
                start = i + 1
        elif len(m.group(1)) <= level:
            return "\n".join(lines[start:i]).strip()
    return "\n".join(lines[start:]).strip() if start is not None else None


def validate_doc(cfg: Config, d: Doc, rep: Report, ids: dict):
    if d.error:
        rep.err(d.rel, f"frontmatter does not parse: {d.error}")
        return
    if d.fm is None:
        rep.err(d.rel, f"no frontmatter, but it lives in the {d.dir_type} folder (run `kb adopt`, or add it)")
        return
    t = d.type
    if t not in REQUIRED:
        rep.err(d.rel, f"unknown type {t!r}")
        return
    if d.dir_type and d.get("type") and d.get("type") != d.dir_type:
        rep.err(d.rel, f"type is {d.get('type')!r} but it lives in the {d.dir_type} folder")
    for k in REQUIRED[t]:
        if d.get(k) in (None, "", []):
            rep.err(d.rel, f"missing `{k}`")
    st = d.get("status")
    if t in STATUSES and st is not None and st not in STATUSES[t]:
        rep.err(d.rel, f"status {st!r} is not one of {', '.join(STATUSES[t])}")
    if t == "finding" and d.get("severity") not in (None, *SEVERITIES):
        rep.err(d.rel, f"severity must be one of {', '.join(SEVERITIES)}")
    if t == "requirement" and d.get("priority") not in (None, *PRIORITIES):
        rep.err(d.rel, f"priority must be one of {', '.join(PRIORITIES)}")
    if t == "change" and d.get("category") not in (None, *cfg.categories):
        rep.err(d.rel, f"category must be one of {', '.join(cfg.categories)}")
    for k in ("date", "last_verified"):
        v = d.get(k)
        if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
            rep.err(d.rel, f"`{k}` must be an ISO date (YYYY-MM-DD), got {v!r}")
    if t in ID_TYPES and d.id:
        prefix = cfg.prefixes[t]
        if not re.fullmatch(rf"{re.escape(prefix)}-\d+", str(d.id)):
            rep.err(d.rel, f"id {d.id!r} does not look like {prefix}-NNN")
        elif not d.path.name.startswith(str(d.id)):
            rep.warn(d.rel, f"file name does not start with its id {d.id}")
        if d.id in ids:
            rep.err(d.rel, f"duplicate id {d.id} (also {ids[d.id].rel})")
        ids[d.id] = d
    if t == "decision" and st == "superseded" and not d.get("superseded_by"):
        rep.err(d.rel, "status superseded needs `superseded_by: ADR-NNNN`")


ID_MENTION = None


def id_pattern(cfg: Config):
    alts = "|".join(re.escape(p) for p in cfg.prefixes.values())
    return re.compile(rf"(?<![\w/-])((?:{alts})-\d{{2,}})\b")


def tracked_files(cfg: Config) -> list[str]:
    out = git(cfg.root, "ls-files", ok_fail=True)
    return out.splitlines() if out else []


def resolve_cited(cfg: Config, d: Doc, p: str, tracked: list[str]) -> Path | None:
    for base in (cfg.root, d.path.parent, cfg.root / cfg.docs):
        if (base / p).exists():
            return base / p
    hits = [t for t in tracked if t == p or t.endswith("/" + p)]
    return cfg.root / hits[0] if len(hits) >= 1 else None


def check_links(cfg: Config, docs: list[Doc], ids: dict, rep: Report):
    pat = id_pattern(cfg)
    tracked = tracked_files(cfg)
    for d in docs:
        if d.fm is None:
            continue
        refs = []
        for k in ("relates", "supersedes", "superseded_by", "duplicate_of"):
            v = d.get(k)
            refs += v if isinstance(v, list) else ([v] if v else [])
        frozen = d.type in ("history", "intake")  # records of the past: they cannot be fixed, only noted
        for r in refs:
            if r not in ids:
                (rep.warn if frozen else rep.err)(d.rel, f"refers to {r}, which does not exist")
        body = re.sub(r"```.*?```", "", d.body, flags=re.S)
        for m in pat.finditer(body):
            if m.group(1) not in ids and m.group(1) != d.id:
                rep.warn(d.rel, f"mentions {m.group(1)}, which does not exist")
        for m in re.finditer(r"\[[^\]]*\]\(([^)\s]+)\)", body):
            target = m.group(1).split("#")[0]
            if not target or re.match(r"^[a-z]+:", target) or target.startswith("/"):
                continue
            if not (d.path.parent / target).exists():
                rep.warn(d.rel, f"broken link to {target}")
        for m in ([] if frozen else re.finditer(r"`([\w./-]+/[\w.-]+\.[A-Za-z0-9]{1,6})(?::(\d+))?`", body)):
            p, line = m.group(1), m.group(2)
            if p.startswith(("http", "~", ".")) or "*" in p or "<" in p:
                continue
            f = resolve_cited(cfg, d, p, tracked)
            if f is None:
                rep.warn(d.rel, f"cites `{p}`, which is not in the repo")
            elif line and f.is_file():
                try:
                    n = sum(1 for _ in f.open(encoding="utf-8", errors="ignore"))
                except OSError:
                    continue
                if int(line) > n:
                    rep.warn(d.rel, f"cites `{p}:{line}` but the file has {n} lines")


def check_stale(cfg: Config, docs: list[Doc], rep: Report):
    if not has_head(cfg.root):
        return
    for d in docs:
        if d.type != "observed" or not d.get("last_verified"):
            continue
        globs = covers_of(d)
        if not globs:
            continue
        files = [p for p in (git(cfg.root, "ls-files") or "").splitlines() if matches_any(p, globs)]
        if not files:
            rep.warn(d.rel, f"covers {globs} but no tracked file matches")
            continue
        last = (git(cfg.root, "log", "-1", "--format=%cs", "--", *files[:500]) or "").strip()
        if last and last > str(d.get("last_verified")):
            rep.warn(d.rel, f"stale: code it covers changed on {last}, last verified {d.get('last_verified')}")


def frontmatter_of(text: str | None) -> tuple[dict, str]:
    if text is None:
        return {}, ""
    try:
        fm, body, _ = split_frontmatter(text)
    except KBError:
        return {}, text
    return fm or {}, body


def old_text_has_no_frontmatter(text: str) -> bool:
    return not (text.startswith("---\n") or text.startswith("---\r\n"))


def check_diff(cfg: Config, mode: str, base: str | None, agent: bool, rep: Report):
    if git(cfg.root, "rev-parse", "--git-dir", ok_fail=True) is None:
        return
    ref = base or "HEAD"
    head = has_head(cfg.root)
    for status, path in changed_files(cfg.root, mode, base):
        if not path.endswith(".md") or Path(path).name in SKIP_NAMES:
            continue
        kind = cfg.type_for_path(path)
        old = old_text(cfg.root, ref, path) if head and status != "A" else None
        new = new_text(cfg.root, mode, path) if status != "D" else None
        ofm, obody = frontmatter_of(old)
        nfm, nbody = frontmatter_of(new)
        kind = nfm.get("type") or ofm.get("type") or kind
        if old is None and status != "A":
            continue
        is_new = old is None
        if not is_new and new is not None and old_text_has_no_frontmatter(old) and nbody.strip() == old.strip():
            continue  # `kb adopt` only added frontmatter; the content is untouched
        if kind == "history" and cfg.rules.get("history_append_only") and not is_new:
            rep.err(path, "history entries are append-only: add a new entry that corrects this one instead of "
                          + ("deleting" if status == "D" else "editing") + " it")
        if kind == "intake" and cfg.rules.get("intake_immutable") and not is_new:
            rep.err(path, "intake is verbatim evidence and never edited; add a new dated intake file instead")
        if kind == "decision" and not is_new and cfg.rules.get("accepted_decisions_immutable") \
                and ofm.get("status") in ("accepted", "rejected", "superseded", "deprecated"):
            a = {k: v for k, v in ofm.items() if k not in ("status", "superseded_by")}
            b = {k: v for k, v in nfm.items() if k not in ("status", "superseded_by")}
            allowed_move = nfm.get("status") in ("superseded", "deprecated", ofm.get("status"))
            if status == "D" or a != b or obody.strip() != nbody.strip() or not allowed_move:
                rep.err(path, f"{ofm.get('id', 'this decision')} is {ofm.get('status')} and immutable; write a new "
                              "decision that supersedes it (only status → superseded + superseded_by may change)")
        if agent and cfg.rules.get("agent_respects_human_owned") and kind in cfg.human_owned:
            if is_new:
                first = STATUSES.get(kind, [None])[0]
                if nfm.get("status") not in (None, first):
                    rep.err(path, f"a new {kind} starts as `{first}`; only a person moves it on "
                                  f"(got {nfm.get('status')!r})")
                continue
            if status == "D":
                rep.err(path, f"deleting a {kind} is a human decision")
                continue
            for field in cfg.human_owned[kind]:
                if field.startswith("#"):
                    if section(obody, field) != section(nbody, field):
                        rep.err(path, f"`{field.lstrip('# ')}` is human-owned; propose the change in your reply "
                                      "or add an open question instead of editing it")
                elif ofm.get(field) != nfm.get(field):
                    rep.err(path, f"`{field}` is human-owned ({ofm.get(field)!r} → {nfm.get(field)!r}); "
                                  "say so in your reply and let a person change it")


def run_check(cfg: Config, mode: str = "worktree", base: str | None = None, agent: bool = False,
              diff_only: bool = False) -> Report:
    rep = Report()
    docs = iter_docs(cfg)
    ids: dict = {}
    for d in docs:
        validate_doc(cfg, d, rep, ids)
    if not diff_only:
        check_links(cfg, docs, ids, rep)
        check_stale(cfg, docs, rep)
    check_diff(cfg, mode, base, agent, rep)
    return rep


def print_report(rep: Report, strict: bool) -> int:
    for e in rep.errors:
        print(f"✗ {e}")
    for w in rep.warnings:
        print(f"⚠ {w}")
    if not rep.errors and not rep.warnings:
        print("✓ knowledge base is consistent")
    else:
        print(f"\n{len(rep.errors)} error(s), {len(rep.warnings)} warning(s)")
    return 1 if rep.errors or (strict and rep.warnings) else 0


def mode_of(args) -> tuple[str, str | None]:
    if args.get("staged"):
        return "staged", None
    if args.get("base"):
        return "base", args["base"]
    return "worktree", None


def cmd_check(args) -> int:
    cfg = load_config()
    mode, base = mode_of(args)
    return print_report(run_check(cfg, mode, base, bool(args.get("agent"))), bool(args.get("strict")))


def cmd_affected(args) -> int:
    cfg = load_config()
    mode, base = mode_of(args)
    changed = [p for _, p in changed_files(cfg.root, mode, base)]
    docs = [d for d in iter_docs(cfg) if d.type == "observed"]
    hits = 0
    for d in docs:
        m = [p for p in changed if matches_any(p, covers_of(d))]
        if m:
            hits += 1
            touched = "updated" if d.rel in changed else "NOT updated"
            print(f"{d.rel}  ({touched}) ← {', '.join(m[:6])}{' …' if len(m) > 6 else ''}")
    code = [p for p in changed if not p.endswith(".md")]
    if code and not hits:
        print("no observed doc covers the changed files" + (
            " (consider adding `covers:` to the doc that describes them)" if docs else ""))
    if code:
        has_hist = any(cfg.type_for_path(p) == "history" for p in changed)
        has_change = any(cfg.type_for_path(p) == "change" for p in changed)
        if not has_hist:
            print("no history entry in this change (kb new history \"…\") — skip only for trivial changes")
        if not has_change:
            print("no changelog fragment (kb new change \"…\" --category …) — skip if nobody would notice")
    return 0


# --------------------------------------------------------------------------- pending / index / show

def open_questions(d: Doc) -> list[str]:
    sec = section(d.body, "## Open questions")
    if not sec:
        return []
    return [ln.strip()[5:].strip() for ln in sec.splitlines() if ln.strip().startswith("- [ ]")]


def collect_pending(cfg: Config, docs: list[Doc]) -> list[tuple[str, str]]:
    out = []
    for d in docs:
        t, st = d.type, d.get("status")
        if t == "decision" and st == "proposed":
            built = d.get("built")
            note = "already built, needs a sign-off" if built in (True, "partial") else "needs a decision"
            out.append(("Decisions", f"{d.id} {d.title} — {note}"))
        elif t == "requirement" and st in ("provisional", "in-review"):
            out.append(("Requirements", f"{d.id} {d.title} — {st}"))
        elif t == "finding" and st == "fixed":
            out.append(("Findings", f"{d.id} {d.title} — fixed, needs verifying"))
        elif t == "finding" and st == "open" and d.get("severity") == "high":
            out.append(("Findings", f"{d.id} {d.title} — open, high severity"))
        elif t == "spec" and st == "draft":
            out.append(("Specs", f"{d.title} — draft"))
        for q in open_questions(d):
            q = q if len(q) <= 140 else q[:137].rstrip() + "…"
            out.append(("Open questions", f"{d.id or d.title}: {q}"))
    return out


def cmd_pending(args) -> int:
    cfg = load_config()
    docs = iter_docs(cfg)
    order = ["Decisions", "Requirements", "Findings", "Specs", "Open questions"]
    items = sorted(collect_pending(cfg, docs), key=lambda x: order.index(x[0]) if x[0] in order else 99)
    if not items:
        print("nothing is waiting on a person")
    group = None
    for g, line in items:
        if g != group:
            print(f"\n{g}")
            group = g
        print(f"  - {line}")
    changes = [d for d in docs if d.type == "change"]
    if changes:
        print(f"\n{len(changes)} unreleased changelog fragment(s) (kb release <version> compiles them)")
    rep = Report()
    check_stale(cfg, docs, rep)
    for w in rep.warnings:
        print(f"⚠ {w}")
    return 0


def link(cfg: Config, d: Doc) -> str:
    idx_dir = (cfg.root / cfg.index).parent
    return os.path.relpath(d.path, idx_dir).replace(os.sep, "/")


def esc(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|")


def build_index(cfg: Config, docs: list[Doc]) -> str:
    out = [INDEX_START, "", "*Generated by `kb index` — edit the documents, not this section.*", ""]
    by = lambda t: [d for d in docs if d.type == t and d.fm is not None]
    dec = sorted(by("decision"), key=lambda d: str(d.id))
    if dec:
        out += ["### Decisions", "", "| ID | Decision | Status | Built |", "|---|---|---|---|"]
        for d in dec:
            st = d.get("status")
            if st == "superseded":
                st = f"superseded by {d.get('superseded_by')}"
            built = {True: "yes", False: "no"}.get(d.get("built"), d.get("built") or "")
            out.append(f"| [{d.id}]({link(cfg, d)}) | {esc(d.title)} | {esc(st)} | {esc(built)} |")
        out.append("")
    req = sorted(by("requirement"), key=lambda d: str(d.id))
    if req:
        out += ["### Requirements", "", "| ID | Requirement | Status | Priority |", "|---|---|---|---|"]
        for d in req:
            out.append(f"| [{d.id}]({link(cfg, d)}) | {esc(d.title)} | {esc(d.get('status'))} | {esc(d.get('priority'))} |")
        out.append("")
    fnd = [d for d in by("finding") if d.get("status") in ("open", "fixed")]
    if fnd:
        sev = {s: i for i, s in enumerate(SEVERITIES)}
        fnd.sort(key=lambda d: (sev.get(d.get("severity"), 9), str(d.id)))
        out += ["### Open findings", "", "| ID | Finding | Severity | Status |", "|---|---|---|---|"]
        for d in fnd:
            out.append(f"| [{d.id}]({link(cfg, d)}) | {esc(d.title)} | {esc(d.get('severity'))} | {esc(d.get('status'))} |")
        out.append("")
    obs = sorted(by("observed"), key=lambda d: d.title.lower())
    if obs:
        out += ["### How the code is (observed)", "", "| Document | Last verified |", "|---|---|"]
        for d in obs:
            out.append(f"| [{esc(d.title)}]({link(cfg, d)}) | {esc(d.get('last_verified'))} |")
        out.append("")
    hist = sorted(by("history"), key=lambda d: (str(d.get("date")), d.path.name), reverse=True)
    if hist:
        out += ["### Recent history", ""]
        for d in hist[:15]:
            out.append(f"- {d.get('date')} — [{esc(d.title)}]({link(cfg, d)})")
        if len(hist) > 15:
            out.append(f"- … {len(hist) - 15} older entries in `{cfg.paths.get('history')}/`")
        out.append("")
    items = collect_pending(cfg, docs)
    ch = by("change")
    out += ["### Waiting on a person", ""]
    if items:
        counts: dict = {}
        for g, _ in items:
            counts[g] = counts.get(g, 0) + 1
        out.append(", ".join(f"{n} {g.lower()}" for g, n in counts.items()) + " — run `kb pending` for the list.")
    else:
        out.append("Nothing.")
    if ch:
        out += ["", f"{len(ch)} unreleased changelog fragment(s)."]
    out += ["", INDEX_END]
    return "\n".join(out)


def cmd_index(args, quiet: bool = False) -> int:
    cfg = load_config()
    idx = cfg.root / cfg.index
    block = build_index(cfg, iter_docs(cfg))
    text = idx.read_text(encoding="utf-8") if idx.exists() else f"# {cfg.root.name}\n"
    if INDEX_START in text and INDEX_END in text:
        pre, rest = text.split(INDEX_START, 1)
        post = rest.split(INDEX_END, 1)[1]
        new = pre + block + post
    else:
        new = text.rstrip() + "\n\n## Index\n\n" + block + "\n"
    if new != text:
        idx.parent.mkdir(parents=True, exist_ok=True)
        idx.write_text(new, encoding="utf-8")
        if not quiet:
            print(f"updated {idx.relative_to(cfg.root)}")
    elif not quiet:
        print("index already up to date")
    return 0


def cmd_show(args) -> int:
    cfg = load_config()
    target = args.get("_0")
    if not target:
        raise KBError("usage: kb show <ID>")
    docs = iter_docs(cfg)
    found = [d for d in docs if str(d.id) == target]
    if not found:
        raise KBError(f"no document with id {target}")
    d = found[0]
    print(f"{d.rel}\n" + "".join(f"  {k}: {yaml_value(v)}\n" for k, v in (d.fm or {}).items()))
    pat = re.compile(rf"(?<![\w-]){re.escape(target)}\b")
    refs = [o.rel for o in docs if o is not d and pat.search(o.text)]
    print("Referenced by:" + ("".join(f"\n  {r}" for r in refs) if refs else " nothing"))
    return 0


# --------------------------------------------------------------------------- release

def cmd_release(args) -> int:
    cfg = load_config()
    version = args.get("_0")
    if not version:
        raise KBError("usage: kb release <version>")
    date = args.get("date") or today()
    frags = [d for d in iter_docs(cfg) if d.type == "change"]
    if not frags:
        raise KBError("no changelog fragments to release")
    groups: dict = {}
    for d in sorted(frags, key=lambda d: d.path.name):
        line = " ".join(d.body.strip().split("\n")).strip()
        line = re.sub(r"^[-*]\s+", "", line)
        refs = d.get("relates") or []
        if refs:
            line += f" ({', '.join(refs)})"
        groups.setdefault(d.get("category"), []).append(line)
    order = [c for c in CATEGORY_ORDER if c in groups] + [c for c in groups if c not in CATEGORY_ORDER]
    sec = [f"## [{version}] — {date}", ""]
    for c in order:
        sec += [f"### {CATEGORY_TITLES.get(c, str(c).title())}", ""] + [f"- {x}" for x in groups[c]] + [""]
    section_text = "\n".join(sec)
    cl = cfg.root / cfg.changelog
    text = cl.read_text(encoding="utf-8") if cl.exists() else render_template("changelog", {})
    m = re.search(r"^## \[?Unreleased\]?.*$", text, re.M | re.I)
    if m:
        nxt = re.search(r"^## ", text[m.end():], re.M)
        insert_at = m.end() + (nxt.start() if nxt else len(text) - m.end())
        new = text[:insert_at].rstrip() + "\n\n" + section_text + "\n" + text[insert_at:].lstrip("\n")
        if not nxt:
            new = text.rstrip() + "\n\n" + section_text
    else:
        h = re.search(r"^# .*$", text, re.M)
        at = h.end() if h else 0
        new = text[:at] + "\n\n" + section_text + "\n" + text[at:].lstrip("\n")
    if args.get("dry-run"):
        print(section_text)
        return 0
    cl.write_text(new.rstrip() + "\n", encoding="utf-8")
    for d in frags:
        d.path.unlink()
    print(f"{cl.relative_to(cfg.root)}: added [{version}] with {len(frags)} entr{'y' if len(frags) == 1 else 'ies'}; "
          "fragments removed (git keeps them)")
    return 0


# --------------------------------------------------------------------------- adopt / split

def table_field(text: str, name: str) -> str | None:
    pats = [rf"^\|\s*\*\*{name}\*\*\s*\|\s*(.+?)\s*\|\s*$", rf"^\*\*{name}:?\*\*:?\s*(.+)$",
            rf"^{name}:\s*(.+)$"]
    for p in pats:
        m = re.search(p, text, re.M | re.I)
        if m:
            return m.group(1).strip()
    return None


def infer_status(raw: str | None, kind: str) -> tuple[str | None, bool]:
    if not raw:
        return None, False
    low = re.sub(r"[*_`~]", "", raw.lower())
    best, pos = None, 10 ** 9
    for s in STATUSES.get(kind, []):
        i = low.find(s)
        if i != -1 and i < pos:
            best, pos = s, i
    built = bool(re.search(r"\b(implemented|executed|in use|built|shipped|created and in use)\b", low))
    return best, built


def cmd_adopt(args) -> int:
    cfg = load_config()
    dry = bool(args.get("dry-run"))
    pat = id_pattern(cfg)
    changed = 0
    for d in iter_docs(cfg):
        if d.fm is not None or d.dir_type not in ("decision", "requirement", "finding", "intake", "history", "spec"):
            continue
        kind = d.dir_type
        fm = {"type": kind}
        h1 = re.search(r"^#\s+(.+)$", d.text, re.M)
        title = h1.group(1).strip() if h1 else d.path.stem
        if kind in ID_TYPES:
            m = re.match(rf"^({re.escape(cfg.prefixes[kind])}-\d+)", d.path.name)
            if m:
                fm["id"] = m.group(1)
                title = re.sub(rf"^{re.escape(m.group(1))}\s*[—–:-]+\s*", "", title)
        fm["title"] = title
        if kind in STATUSES:
            st, built = infer_status(table_field(d.text, "Status"), kind)
            fm["status"] = st or STATUSES[kind][0]
            if kind == "decision" and fm["status"] == "proposed" and built:
                fm["built"] = True
            if st is None:
                print(f"  ? {d.rel}: no recognisable status, defaulting to {fm['status']}")
        if kind == "requirement":
            pr = table_field(d.text, "Priority") or ""
            m = re.search(r"P[0-3]", pr)
            fm["priority"] = m.group(0) if m else "P2"
        date = None
        for f in ("Date", "Created", "Fecha"):
            v = table_field(d.text, f)
            m = re.search(r"\d{4}-\d{2}-\d{2}", v or "")
            if m:
                date = m.group(0)
                break
        m = re.match(r"^(\d{4}-\d{2}-\d{2})", d.path.name)
        fm["date"] = date or (m.group(1) if m else today())
        if kind == "intake":
            fm["source"] = table_field(d.text, "Source") or "unknown"
        if kind == "finding":
            fm["severity"] = "medium"
        rel_text = " ".join(filter(None, [table_field(d.text, x) for x in ("Related", "Depends on", "Blocks", "Supersedes")]))
        rel = sorted({x for x in pat.findall(rel_text) if x != fm.get("id")})
        if rel:
            fm["relates"] = rel
        if kind == "decision" and fm.get("status") == "superseded":
            m = re.search(r"superseded by\s+(\S+)", (table_field(d.text, "Status") or ""), re.I)
            if m:
                fm["superseded_by"] = m.group(1).strip("*`,.")
        print(f"{'would add' if dry else 'added'} frontmatter to {d.rel}: "
              + ", ".join(f"{k}={yaml_value(v)}" for k, v in fm.items() if k not in ("type", "title")))
        if not dry:
            d.path.write_text(dump_frontmatter(fm) + "\n" + d.text, encoding="utf-8")
        changed += 1
    if not changed:
        print("nothing to adopt: every typed document already has frontmatter")
    elif not dry:
        print("\nThe old status tables are left in place. Frontmatter is now the source of truth; review the "
              "statuses above (free-text ones were mapped to their first keyword) before committing.")
    return 0


HEADING_RE = re.compile(r"^##\s+((\d{4}-\d{2})(-\d{2})?(?:\s+to\s+[\d-]+)?)\s*[—–:]+\s*(.+?)\s*$")


def rewrite_links(body: str, old_dir: Path, new_dir: Path) -> str:
    def fix(m):
        target = m.group(2)
        path, _, anchor = target.partition("#")
        if not path or re.match(r"^[a-z]+:", path) or path.startswith("/"):
            return m.group(0)
        new = os.path.relpath((old_dir / path).resolve(), new_dir.resolve()).replace(os.sep, "/")
        return f"[{m.group(1)}]({new}{'#' + anchor if anchor else ''})"
    return re.sub(r"\[([^\]]*)\]\(([^)\s]+)\)", fix, body)


def cmd_split(args) -> int:
    cfg = load_config()
    src = args.get("_0")
    if not src:
        raise KBError("usage: kb split <file>")
    path = (Path.cwd() / src).resolve()
    text = path.read_text(encoding="utf-8")
    hist = cfg.dir_for("history")
    entries, cur, leftovers = [], None, []
    for ln in text.splitlines():
        m = HEADING_RE.match(ln)
        if m and not ln.startswith("## YYYY"):
            full = bool(m.group(3)) and m.group(1) == m.group(2) + m.group(3)
            date = m.group(2) + (m.group(3) or "-01")
            title = m.group(4) if full else f"{m.group(1)} — {m.group(4)}"
            cur = {"date": date, "title": title, "lines": []}
            entries.append(cur)
        elif re.match(r"^#{1,2}\s", ln):
            if ln.startswith("## "):
                leftovers.append(ln[3:].strip())
            cur = None
        elif cur is not None:
            cur["lines"].append(ln)
    if not entries:
        raise KBError("no `## YYYY-MM-DD — Title` entries found")
    pat = id_pattern(cfg)
    dry = bool(args.get("dry-run"))
    for e in entries:
        body = "\n".join(e["lines"]).strip()
        body = re.sub(r"\n-{3,}\s*$", "", body).strip()
        body = rewrite_links(body, path.parent, hist)
        fm = {"type": "history", "title": e["title"], "date": e["date"]}
        req = re.search(r"^\*\*Requirements?:\*\*\s*(.+)$", body, re.M)
        rel = sorted(set(pat.findall(req.group(1)))) if req else []
        if rel:
            fm["relates"] = rel
        who = re.search(r"^\*\*Who:\*\*\s*(.+)$", body, re.M)
        if who:
            fm["who"] = who.group(1).strip()
        target = unique_path(hist / f"{e['date']}-{slugify(e['title'])}.md")
        if dry:
            print(f"would write {target.relative_to(cfg.root)}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(dump_frontmatter(fm) + "\n" + body + "\n", encoding="utf-8")
    print(f"{'would split' if dry else 'split'} {len(entries)} entries into {hist.relative_to(cfg.root)}/")
    if leftovers:
        print("sections that are not entries stay in the original file: " + ", ".join(leftovers))
    if not dry:
        print(f"{path.name} is unchanged. Replace its log with a pointer to {hist.relative_to(cfg.root)}/ "
              "in the same commit, so there is one record, not two.")
    return 0


# --------------------------------------------------------------------------- hooks

COMMIT_RE = re.compile(r"(?:^|[;&|]\s*|\s)git\s+(?:-C\s+\S+\s+|-c\s+\S+\s+)*commit\b")


def cmd_hook(args) -> int:
    """Claude Code PreToolUse hook: block an agent's `git commit` that breaks the knowledge base rules.

    It is a linter, not a sandbox, so it fails open: anything unexpected lets the call through."""
    try:
        data = json.loads(sys.stdin.read() or "{}")
        if data.get("tool_name") != "Bash":
            return 0
        cmd = (data.get("tool_input") or {}).get("command") or ""
        if not COMMIT_RE.search(cmd):
            return 0
        cwd = Path(data.get("cwd") or os.getcwd())
        m = re.search(r"git\s+-C\s+(\S+)", cmd)
        if m:
            cwd = (cwd / m.group(1).strip("\"'")).resolve()
        try:
            cfg = load_config(cwd)
        except KBError:
            return 0
        mode = "worktree" if re.search(r"\scommit\b[^;&|]*\s(-a|--all|-am|-[a-z]*a[a-z]*)\b", cmd) else "staged"
        rep = run_check(cfg, mode, None, agent=True, diff_only=True)
        if rep.errors:
            print("knowledge-base: this commit breaks the knowledge base rules:\n"
                  + "\n".join(f"  - {e}" for e in rep.errors)
                  + "\nFix these (or leave human-owned changes to a person) and commit again.", file=sys.stderr)
            return 2
        return 0
    except Exception as e:  # noqa: BLE001 - fail open by design
        print(f"knowledge-base hook skipped: {e}", file=sys.stderr)
        return 0


def cmd_install_git_hook(args) -> int:
    cfg = load_config()
    gitdir = (git(cfg.root, "rev-parse", "--git-path", "hooks") or "").strip()
    hooks = (cfg.root / gitdir) if gitdir else cfg.root / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "pre-commit"
    line = f'python3 "{Path(__file__).resolve()}" check --staged || exit 1'
    if hook.exists():
        content = hook.read_text(encoding="utf-8")
        if "kb.py" in content:
            print(f"{hook} already runs kb")
            return 0
        hook.write_text(content.rstrip() + "\n" + line + "\n", encoding="utf-8")
    else:
        hook.write_text("#!/bin/sh\n# knowledge-base: keep docs/ consistent\n" + line + "\n", encoding="utf-8")
    hook.chmod(0o755)
    print(f"installed {hook} (humans: schema, append-only and immutability rules; ownership rules are for agents)")
    return 0


# --------------------------------------------------------------------------- self-test

def cmd_self_test(args) -> int:
    me = Path(__file__).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="kb-selftest-"))
    results = []

    def run(*a, input_=None, cwd=None):
        p = subprocess.run([sys.executable, str(me), *a], cwd=cwd or tmp, capture_output=True, text=True,
                           input=input_)
        return p.returncode, p.stdout + p.stderr

    def sh(*a):
        subprocess.run(a, cwd=tmp, check=True, capture_output=True)

    def expect(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    def edit(rel, old, new):
        f = tmp / rel
        t = f.read_text(encoding="utf-8")
        assert old in t, f"{old!r} not in {rel}"
        f.write_text(t.replace(old, new, 1), encoding="utf-8")

    def hook(cmd):
        return run("hook", input_=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd},
                                              "cwd": str(tmp)}))

    try:
        sh("git", "init", "-q")
        sh("git", "config", "user.name", "Test")
        sh("git", "config", "user.email", "t@example.com")
        code, out = run("init", "--profile", "team")
        expect("init creates config and folders", code == 0 and (tmp / "kb.config.yml").exists()
               and (tmp / "docs/decisions").is_dir(), out)
        _, adr = run("new", "decision", "Use a queue: for uploads")
        _, req = run("new", "requirement", "Uploads survive bad signal")
        _, fnd = run("new", "finding", "Upload hangs at 99%", "--severity", "high")
        _, hist = run("new", "history", "Upload queue added", "--relates", "R-001")
        _, chg = run("new", "change", "Uploads resume after losing signal", "--category", "fixed")
        _, intake = run("new", "intake", "Call with the field team", "--source", "field lead")
        adr, req, fnd, hist, chg, intake = (x.strip() for x in (adr, req, fnd, hist, chg, intake))
        expect("new numbers ids", adr.endswith("ADR-0001-use-a-queue-for-uploads.md") and "R-001" in req
               and "F-001" in fnd, f"{adr} {req} {fnd}")
        code, out = run("check")
        expect("fresh knowledge base passes check", code == 0, out)
        sh("git", "add", "-A")
        sh("git", "commit", "-q", "-m", "kb")

        edit(hist, "## What changed", "## What changed (edited)")
        code, out = run("check")
        expect("editing a history entry fails", code == 1 and "append-only" in out, out)
        code, out = hook("git commit -am 'x'")
        expect("hook blocks an agent commit -a that edits history", code == 2, out)
        sh("git", "checkout", "-q", "--", hist)

        edit(adr, "status: proposed", "status: accepted")
        code, out = run("check", "--agent")
        expect("agent accepting a decision fails (team)", code == 1 and "human-owned" in out, out)
        code, out = run("check")
        expect("a person accepting a decision passes", code == 0, out)
        sh("git", "commit", "-qam", "accept")

        edit(adr, "## Context", "## Context\n\nSneaky rewrite.")
        code, out = run("check")
        expect("editing an accepted decision fails", code == 1 and "immutable" in out, out)
        sh("git", "checkout", "-q", "--", adr)

        _, adr2 = run("new", "decision", "Use a different queue")
        edit(adr, "status: accepted", "status: superseded\nsuperseded_by: ADR-0002")
        code, out = run("check")
        expect("superseding an accepted decision passes", code == 0, out)
        sh("git", "add", "-A")
        sh("git", "commit", "-qm", "supersede")

        edit(req, "priority: P2", "priority: P0")
        code, out = run("check", "--agent")
        expect("agent changing requirement priority fails", code == 1 and "priority" in out, out)
        sh("git", "checkout", "-q", "--", req)
        edit(req, "## Current behaviour\n", "## Current behaviour\n\nObserved: uploads restart from zero.\n")
        code, out = run("check", "--agent")
        expect("agent editing Current behaviour passes", code == 0, out)
        edit(req, "## Acceptance criteria\n", "## Acceptance criteria\n\n- [ ] new criterion\n")
        code, out = run("check", "--agent")
        expect("agent editing Acceptance criteria fails", code == 1 and "Acceptance criteria" in out, out)
        sh("git", "checkout", "-q", "--", req)

        edit(intake, "## What was said", "## What was said\n\nparaphrased")
        code, out = run("check")
        expect("editing intake fails", code == 1 and "intake" in out, out)
        sh("git", "checkout", "-q", "--", intake)

        edit(fnd, "status: open", "status: broken")
        code, out = run("check")
        expect("unknown status fails", code == 1 and "not one of" in out, out)
        sh("git", "checkout", "-q", "--", fnd)

        edit(fnd, "## What happens", "## What happens\n\nSee R-099 and `src/missing.ts:4`.")
        code, out = run("check", "--strict")
        expect("dangling id and missing file are warnings", code == 1 and "R-099" in out
               and "src/missing.ts" in out, out)
        sh("git", "checkout", "-q", "--", fnd)

        (tmp / "src").mkdir()
        (tmp / "src/upload.ts").write_text("export const x = 1\n", encoding="utf-8")
        _, obs = run("new", "observed", "Upload pipeline")
        obs = obs.strip()
        edit(obs, "covers: []", "covers: [src/**]")
        edit(obs, "last_verified: " + today(), "last_verified: 2000-01-01")
        sh("git", "add", "-A")
        sh("git", "commit", "-qm", "code")
        code, out = run("check")
        expect("stale observed doc is warned", "stale" in out, out)
        (tmp / "src/upload.ts").write_text("export const x = 2\n", encoding="utf-8")
        code, out = run("affected")
        expect("affected maps code to observed doc", "upload-pipeline.md" in out and "NOT updated" in out, out)
        sh("git", "checkout", "-q", "--", "src/upload.ts")

        code, out = run("pending")
        expect("pending lists provisional requirement and high finding", "R-001" in out and "F-001" in out, out)
        code, out = run("index")
        idx = (tmp / "docs/README.md").read_text(encoding="utf-8")
        expect("index renders tables", "ADR-0001" in idx and "| [R-001]" in idx and INDEX_START in idx, out)

        code, out = run("release", "1.0.0", "--date", "2026-01-01")
        cl = (tmp / "CHANGELOG.md").read_text(encoding="utf-8")
        expect("release compiles fragments", code == 0 and "## [1.0.0] — 2026-01-01" in cl
               and "### Fixed" in cl and not (tmp / chg).exists(), out + cl)
        expect("release keeps Unreleased on top", cl.index("Unreleased") < cl.index("[1.0.0]"), cl)

        code, out = hook("ls -la")
        expect("hook ignores non-commit commands", code == 0, out)
        code, out = run("hook", input_="not json")
        expect("hook fails open on bad input", code == 0, out)

        legacy = tmp / "docs/decisions/ADR-0003-legacy-choice.md"
        legacy.write_text("# ADR-0003 — Legacy choice\n\n| | |\n|---|---|\n| **Status** | **Proposed** — "
                          "implemented on `dev`, awaiting a human decision |\n| **Date** | 2025-05-01 |\n"
                          "| **Related** | R-001, ADR-0001 |\n\n## Context\n", encoding="utf-8")
        code, out = run("check")
        expect("file without frontmatter in a typed folder fails", code == 1 and "no frontmatter" in out, out)
        code, out = run("adopt")
        fm, _, _ = split_frontmatter(legacy.read_text(encoding="utf-8"))
        expect("adopt infers status, built, date, relates", fm and fm.get("status") == "proposed"
               and fm.get("built") is True and fm.get("date") == "2025-05-01"
               and fm.get("relates") == ["ADR-0001", "R-001"], f"{out} {fm}")

        log = tmp / "docs/build-history.md"
        log.write_text("# Build history\n\n## 2025-02-02 — Second thing\n\n**Requirement:** R-001\n**Who:** Ana\n\n"
                       "Body two.\n\n---\n\n## 2025-01-01 — First: thing\n\nBody one.\n", encoding="utf-8")
        code, out = run("split", "docs/build-history.md")
        files = sorted(p.name for p in (tmp / "docs/history").glob("2025-*.md"))
        expect("split writes one file per entry", files == ["2025-01-01-first-thing.md",
                                                            "2025-02-02-second-thing.md"], f"{out} {files}")
        code, out = run("check")
        expect("split output passes check", "2025-" not in out or code == 0, out)

        solo = Path(tempfile.mkdtemp(prefix="kb-solo-"))
        subprocess.run(["git", "init", "-q"], cwd=solo, check=True)
        code, out = run("init", "--profile", "solo", cwd=solo)
        _, d1 = run("new", "decision", "Egg price is 500 coins", cwd=solo)
        edit_path = solo / d1.strip()
        edit_path.write_text(edit_path.read_text(encoding="utf-8").replace("status: proposed", "status: accepted"),
                             encoding="utf-8")
        code, out = run("check", "--agent", cwd=solo)
        expect("solo profile lets the agent record an accepted decision", code == 0, out)
        code, out = run("new", "intake", "x", cwd=solo)
        expect("solo profile has no intake", code != 0 and "intake" in out, out)
        shutil.rmtree(solo, ignore_errors=True)
    except Exception as e:  # noqa: BLE001
        results.append(("self-test crashed", False, repr(e)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    width = max(len(n) for n, _, _ in results)
    failed = 0
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}")
        if not ok:
            failed += 1
            print("      " + detail.strip().replace("\n", "\n      ")[:1500])
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


# --------------------------------------------------------------------------- main

COMMANDS = {
    "init": cmd_init, "new": cmd_new, "check": cmd_check, "affected": cmd_affected,
    "pending": cmd_pending, "index": cmd_index, "release": cmd_release, "show": cmd_show,
    "adopt": cmd_adopt, "split": cmd_split, "hook": cmd_hook,
    "install-git-hook": cmd_install_git_hook, "self-test": cmd_self_test,
}
FLAGS = {"staged", "agent", "strict", "dry-run"}


def parse_args(argv: list[str]) -> dict:
    out, pos, i = {}, 0, 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            if "=" in key:
                k, v = key.split("=", 1)
                out[k] = v
            elif key in FLAGS:
                out[key] = True
            elif i + 1 < len(argv):
                out[key] = argv[i + 1]
                i += 1
            else:
                raise KBError(f"--{key} needs a value")
        else:
            out[f"_{pos}"] = a
            pos += 1
        i += 1
    return out


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = COMMANDS.get(argv[0])
    if not cmd:
        print(f"unknown command {argv[0]!r}\n{__doc__}", file=sys.stderr)
        return 2
    try:
        return cmd(parse_args(argv[1:])) or 0
    except KBError as e:
        print(f"kb: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
