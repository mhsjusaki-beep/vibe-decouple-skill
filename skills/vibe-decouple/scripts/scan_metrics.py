#!/usr/bin/env python3
"""
scan_metrics.py - Language-agnostic static health & coupling scanner for Vibe Coding projects.
Zero external dependencies (Python 3.8+ standard library only).

Usage:
    python scan_metrics.py [target_dir] [--top 15] [--max-file-lines 300] [--max-func-lines 60] [--json]
"""

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

IGNORE_DIRS: Set[str] = {
    ".git", ".hg", ".svn",
    "node_modules", "bower_components", "jspm_packages",
    "dist", "build", "out", "target", "bin", "obj", "pkg", "release", "debug",
    ".venv", "venv", "env", ".env", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".next", ".nuxt", ".svelte-kit", ".astro", ".turbo", ".cache", ".parcel-cache",
    "vendor", "third_party", "Pods", ".gradle", ".idea", ".vscode",
    "coverage", "htmlcov", ".tox", "eggs", ".eggs",
}

CODE_EXTENSIONS: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript (JSX)",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (TSX)",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".cs": "C#",
    ".c": "C",
    ".h": "C/C++ Header",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++ Header",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".dart": "Dart",
    ".scala": "Scala",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".lua": "Lua",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".ex": "Elixir",
    ".exs": "Elixir",
}

BRACE_LANG_EXTS: Set[str] = {
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".go", ".rs", ".java", ".kt", ".kts", ".cs",
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp",
    ".php", ".swift", ".dart", ".scala", ".vue", ".svelte",
}

# Patterns for heuristic function detection in brace-based languages
FUNC_PATTERNS = [
    # JS/TS: function foo(...) {  / async function foo(...) {
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("),
    # JS/TS arrow: const foo = (...) => { / export const foo = async (...) => {
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?\(?[^=]*\)?\s*=>\s*\{"),
    # Go: func (r *Recv) Name(...) ... {  / func Name(...)
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][\w]*)\s*\("),
    # Rust: pub async fn name(...)
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_][\w]*)\s*[<(]"),
    # Java/C#/C++/Kotlin/Dart/PHP/Swift methods
    re.compile(
        r"^\s*(?:public|private|protected|internal|static|final|override|virtual|async|suspend|fun|func|function)\s+"
        r"(?:[\w<>\[\]?*&:,.\s]+\s+)?([A-Za-z_][\w]*)\s*\([^;]*\)\s*(?:->\s*[\w<>\[\]?&\s]+)?\s*\{"
    ),
]

CONTROL_KEYWORDS = {"if", "for", "while", "switch", "catch", "else", "try", "do", "match", "select", "synchronized"}

# Patterns for global / shared mutable state signals
GLOBAL_STATE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("global keyword", re.compile(r"^\s*global\s+[A-Za-z_$][\w$]*")),
    ("browser/node globalThis/window write", re.compile(r"\b(?:window|globalThis|global)\.[A-Za-z_$][\w$]*\s*=")),
    ("C/C++ extern mutable", re.compile(r"^\s*extern\s+(?!const\b)[\w\s\*]+;")),
    ("Rust static mut", re.compile(r"\bstatic\s+mut\b")),
    ("JS/TS exported mutable let/var", re.compile(r"^\s*export\s+(?:let|var)\s+[A-Za-z_$][\w$]*")),
    ("Go package-level var", re.compile(r"^var\s+(?:\(|[A-Za-z_][\w]*)")),
]

# Import extraction regexes (relative / local module candidates)
IMPORT_REGEXES = [
    # JS/TS: import ... from '...' / export ... from '...'
    re.compile(r"""(?:import|export)\s+[^'"]*?\s+from\s+['"]([^'"]+)['"]"""),
    # JS/TS: import '...' / require('...')
    re.compile(r"""(?:require|import)\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""^\s*import\s+['"]([^'"]+)['"]"""),
    # C/C++ local include
    re.compile(r"""^\s*#include\s+"([^"]+)\""""),
    # PHP require/include
    re.compile(r"""(?:require|include)(?:_once)?\s*\(?\s*['"]([^'"]+)['"]"""),
]


def is_ignored_dir(dirname: str) -> bool:
    return dirname in IGNORE_DIRS or (dirname.startswith(".") and dirname not in {".", ".."})


def collect_source_files(root: Path, max_file_bytes: int = 2 * 1024 * 1024) -> List[Path]:
    files: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not is_ignored_dir(d))
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            if ext not in CODE_EXTENSIONS:
                continue
            try:
                if fpath.stat().st_size > max_file_bytes:
                    continue
            except OSError:
                continue
            files.append(fpath)
    return files


def read_lines_safe(path: Path) -> Optional[List[str]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return text.splitlines()
    except OSError:
        return None


def analyze_python_file(rel_path: str, lines: List[str]) -> Tuple[List[dict], List[str], List[dict]]:
    """Use Python AST for accurate function metrics, imports, and module-level mutable globals."""
    functions: List[dict] = []
    imports: List[str] = []
    globals_found: List[dict] = []

    source = "\n".join(lines)
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return functions, imports, globals_found

    # Module-level mutable containers (dict/list/set assigned at top level, lowercase/mixed names)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if isinstance(node.value, (ast.Dict, ast.List, ast.Set)):
                for target in node.targets:
                    if isinstance(target, ast.Name) and not target.id.isupper():
                        globals_found.append({
                            "file": rel_path,
                            "line": node.lineno,
                            "signal": f"module-level mutable `{target.id}`",
                        })

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_lineno = getattr(node, "end_lineno", node.lineno)
            length = end_lineno - node.lineno + 1
            arg_count = len(node.args.args) + len(node.args.kwonlyargs) + len(getattr(node.args, "posonlyargs", []))
            functions.append({
                "file": rel_path,
                "name": node.name,
                "start": node.lineno,
                "end": end_lineno,
                "lines": length,
                "params": arg_count,
            })
        elif isinstance(node, ast.Global):
            globals_found.append({
                "file": rel_path,
                "line": node.lineno,
                "signal": f"`global {', '.join(node.names)}`",
            })
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            mod = node.module or ""
            imports.append(f"{prefix}{mod}")

    return functions, imports, globals_found


def analyze_brace_file(rel_path: str, lines: List[str]) -> Tuple[List[dict], List[str], List[dict]]:
    """Heuristic analyzer for brace-based languages (JS/TS/Go/Rust/Java/C#/C++/PHP/Swift/Dart/etc.)."""
    functions: List[dict] = []
    imports: List[str] = []
    globals_found: List[dict] = []

    n = len(lines)
    i = 0
    while i < n:
        line = lines[i]
        # Extract imports
        for rx in IMPORT_REGEXES:
            for m in rx.finditer(line):
                imports.append(m.group(1))

        # Check global state patterns
        for label, rx in GLOBAL_STATE_PATTERNS:
            if rx.search(line):
                globals_found.append({
                    "file": rel_path,
                    "line": i + 1,
                    "signal": f"{label}: `{line.strip()[:60]}`",
                })
                break

        # Detect function start
        func_name = None
        for rx in FUNC_PATTERNS:
            m = rx.match(line)
            if m:
                cand = m.group(1)
                if cand not in CONTROL_KEYWORDS:
                    func_name = cand
                    break

        if func_name:
            # Track brace depth from this line forward (look ahead up to 3 lines for opening '{')
            brace_depth = 0
            found_open = False
            start_line = i + 1
            j = i
            while j < n:
                # Strip quoted strings crudely to reduce false braces
                cleaned = re.sub(r"""(['"`])(?:\\.|(?!\1).)*\1""", "", lines[j])
                cleaned = re.sub(r"//.*$", "", cleaned)
                opens = cleaned.count("{")
                closes = cleaned.count("}")
                if opens > 0:
                    found_open = True
                brace_depth += opens - closes
                if found_open and brace_depth <= 0:
                    end_line = j + 1
                    functions.append({
                        "file": rel_path,
                        "name": func_name,
                        "start": start_line,
                        "end": end_line,
                        "lines": end_line - start_line + 1,
                        "params": None,
                    })
                    break
                if not found_open and j - i > 3:
                    break
                j += 1
        i += 1

    return functions, imports, globals_found


def resolve_local_dependency(src_rel: str, raw_import: str, all_files_set: Set[str], stem_index: Dict[str, List[str]]) -> Optional[str]:
    """Resolve an import string to a local project file path if possible."""
    src_path = Path(src_rel)
    src_dir = src_path.parent

    # 1. Relative path style (./foo, ../bar, #include "foo.h")
    if raw_import.startswith(".") or "/" in raw_import:
        # Handle Python leading dots like .utils or ..core.db
        if raw_import.startswith(".") and "/" not in raw_import:
            dots = len(raw_import) - len(raw_import.lstrip("."))
            rest = raw_import[dots:].replace(".", "/")
            base = src_dir
            for _ in range(max(0, dots - 1)):
                base = base.parent
            cand_base = (base / rest) if rest else base
        else:
            cand_base = (src_dir / raw_import)

        try:
            norm = Path(os.path.normpath(str(cand_base))).as_posix()
        except ValueError:
            return None

        if norm in all_files_set:
            return norm
        for ext in CODE_EXTENSIONS:
            if f"{norm}{ext}" in all_files_set:
                return f"{norm}{ext}"
            if f"{norm}/index{ext}" in all_files_set:
                return f"{norm}/index{ext}"
            if f"{norm}/__init__.py" in all_files_set:
                return f"{norm}/__init__.py"

    # 2. Dotted module path (Python: pkg.sub.mod)
    if "." in raw_import and not raw_import.startswith("."):
        as_path = raw_import.replace(".", "/")
        for suffix in (".py", "/__init__.py"):
            if f"{as_path}{suffix}" in all_files_set:
                return f"{as_path}{suffix}"

    # 3. Direct stem match (single-file local Python import like `import utils`)
    if raw_import in stem_index and len(stem_index[raw_import]) == 1:
        target = stem_index[raw_import][0]
        if target != src_rel:
            return target

    return None


def find_cycles(graph: Dict[str, Set[str]], max_cycles: int = 10) -> List[List[str]]:
    """Find elementary directed cycles using bounded DFS."""
    cycles: List[List[str]] = []
    seen_canonical: Set[Tuple[str, ...]] = set()
    nodes = sorted(graph.keys())

    for start in nodes:
        if len(cycles) >= max_cycles:
            break
        stack: List[Tuple[str, List[str]]] = [(start, [start])]
        visited_local: Set[str] = set()
        while stack and len(cycles) < max_cycles:
            curr, path = stack.pop()
            if len(path) > 6:
                continue
            for nxt in sorted(graph.get(curr, ())):
                if nxt == start and len(path) >= 2:
                    # Canonicalize cycle by rotating smallest element first
                    min_idx = min(range(len(path)), key=lambda k: path[k])
                    canon = tuple(path[min_idx:] + path[:min_idx])
                    if canon not in seen_canonical:
                        seen_canonical.add(canon)
                        cycles.append(list(canon) + [canon[0]])
                elif nxt not in path and nxt > start and nxt not in visited_local:
                    visited_local.add(nxt)
                    stack.append((nxt, path + [nxt]))
    return cycles


def find_duplicate_blocks(file_lines_map: Dict[str, List[str]], window: int = 8, max_groups: int = 10) -> List[dict]:
    """Detect repeated normalized code blocks (copy-paste / reinvented wheels)."""
    comment_prefix = re.compile(r"^\s*(?:#|//|/\*|\*|--|<!--)")
    block_occurrences: Dict[str, List[Tuple[str, int]]] = defaultdict(list)

    for rel_path, lines in file_lines_map.items():
        norm_lines: List[Tuple[int, str]] = []
        for idx, raw in enumerate(lines, start=1):
            s = raw.strip()
            if not s or len(s) < 6 or comment_prefix.match(s):
                continue
            # Ignore pure braces/brackets/import lines
            if s in {"{", "}", "};", "},", ");", "],", "pass", "return", "break", "continue"}:
                continue
            if s.startswith(("import ", "from ", "#include", "using ", "package ")):
                continue
            compact = re.sub(r"\s+", " ", s)
            norm_lines.append((idx, compact))

        if len(norm_lines) < window:
            continue

        seen_in_file: Set[str] = set()
        for k in range(len(norm_lines) - window + 1):
            chunk = "\n".join(text for _, text in norm_lines[k:k + window])
            if len(chunk) < 120:
                continue
            h = hashlib.md5(chunk.encode("utf-8")).hexdigest()
            if h not in seen_in_file:
                seen_in_file.add(h)
                block_occurrences[h].append((rel_path, norm_lines[k][0]))

    # Keep blocks occurring in >=2 places (preferably across files or far apart)
    duplicates: List[dict] = []
    used_anchors: Set[Tuple[str, int]] = set()
    for h, locs in sorted(block_occurrences.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len(locs) < 2:
            continue
        # Skip adjacent overlapping windows from the same duplicate region
        filtered = []
        for f, ln in locs:
            if any(af == f and abs(aln - ln) < window for af, aln in used_anchors):
                continue
            filtered.append((f, ln))
        if len(filtered) < 2:
            continue
        for item in filtered:
            used_anchors.add(item)
        duplicates.append({
            "count": len(filtered),
            "window_lines": window,
            "locations": [f"{f}:{ln}" for f, ln in filtered[:6]],
        })
        if len(duplicates) >= max_groups:
            break

    return duplicates


def scan_project(root: Path, max_file_lines: int, max_func_lines: int, top_n: int) -> dict:
    files = collect_source_files(root)
    rel_files = [f.relative_to(root).as_posix() for f in files]
    all_files_set = set(rel_files)

    stem_index: Dict[str, List[str]] = defaultdict(list)
    for rf in rel_files:
        stem_index[Path(rf).stem].append(rf)

    lang_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"files": 0, "lines": 0})
    file_metrics: List[dict] = []
    all_functions: List[dict] = []
    all_globals: List[dict] = []
    raw_imports_by_file: Dict[str, List[str]] = {}
    file_lines_map: Dict[str, List[str]] = {}

    total_lines = 0
    total_non_empty = 0

    for fpath, rel in zip(files, rel_files):
        lines = read_lines_safe(fpath)
        if lines is None:
            continue
        file_lines_map[rel] = lines
        line_count = len(lines)
        non_empty = sum(1 for ln in lines if ln.strip())
        total_lines += line_count
        total_non_empty += non_empty

        ext = fpath.suffix.lower()
        lang = CODE_EXTENSIONS.get(ext, "Other")
        lang_stats[lang]["files"] += 1
        lang_stats[lang]["lines"] += line_count

        if ext == ".py":
            funcs, imps, globs = analyze_python_file(rel, lines)
        elif ext in BRACE_LANG_EXTS:
            funcs, imps, globs = analyze_brace_file(rel, lines)
        else:
            funcs, imps, globs = [], [], []
            for idx, line in enumerate(lines, start=1):
                for label, rx in GLOBAL_STATE_PATTERNS:
                    if rx.search(line):
                        globs.append({"file": rel, "line": idx, "signal": label})

        all_functions.extend(funcs)
        all_globals.extend(globs)
        raw_imports_by_file[rel] = imps

        file_metrics.append({
            "file": rel,
            "lang": lang,
            "lines": line_count,
            "non_empty": non_empty,
            "func_count": len(funcs),
            "import_count": len(set(imps)),
        })

    # Build local dependency graph
    dep_graph: Dict[str, Set[str]] = defaultdict(set)
    fan_in: Dict[str, int] = defaultdict(int)
    for src, imps in raw_imports_by_file.items():
        for imp in imps:
            target = resolve_local_dependency(src, imp, all_files_set, stem_index)
            if target and target != src:
                if target not in dep_graph[src]:
                    dep_graph[src].add(target)
                    fan_in[target] += 1

    cycles = find_cycles(dep_graph)
    duplicates = find_duplicate_blocks(file_lines_map)

    oversized_files = sorted(
        [m for m in file_metrics if m["lines"] >= max_file_lines],
        key=lambda x: x["lines"],
        reverse=True,
    )[:top_n]

    largest_files = sorted(file_metrics, key=lambda x: x["lines"], reverse=True)[:top_n]

    long_functions = sorted(
        [fn for fn in all_functions if fn["lines"] >= max_func_lines],
        key=lambda x: x["lines"],
        reverse=True,
    )[:top_n]

    top_fan_out = sorted(
        [{"file": f, "local_imports": len(targets), "targets": sorted(targets)[:8]} for f, targets in dep_graph.items() if len(targets) > 0],
        key=lambda x: x["local_imports"],
        reverse=True,
    )[:top_n]

    top_fan_in = sorted(
        [{"file": f, "imported_by": cnt} for f, cnt in fan_in.items() if cnt > 0],
        key=lambda x: x["imported_by"],
        reverse=True,
    )[:top_n]

    return {
        "root": str(root.resolve()),
        "summary": {
            "total_files": len(file_metrics),
            "total_lines": total_lines,
            "non_empty_lines": total_non_empty,
            "languages": dict(sorted(lang_stats.items(), key=lambda kv: kv[1]["lines"], reverse=True)),
            "oversized_file_threshold": max_file_lines,
            "long_func_threshold": max_func_lines,
            "oversized_file_count": sum(1 for m in file_metrics if m["lines"] >= max_file_lines),
            "long_func_count": sum(1 for fn in all_functions if fn["lines"] >= max_func_lines),
            "global_state_signals_count": len(all_globals),
            "cycle_count": len(cycles),
            "duplicate_block_groups": len(duplicates),
        },
        "largest_files": largest_files,
        "oversized_files": oversized_files,
        "long_functions": long_functions,
        "top_fan_out": top_fan_out,
        "top_fan_in": top_fan_in,
        "cycles": cycles,
        "global_state_signals": all_globals[:top_n * 2],
        "duplicate_blocks": duplicates,
    }


def format_markdown(report: dict) -> str:
    s = report["summary"]
    out: List[str] = []
    out.append(f"# Static Coupling & Health Scan Report")
    out.append(f"- **Target**: `{report['root']}`")
    out.append(
        f"- **Scale**: {s['total_files']} source files, {s['total_lines']} total lines "
        f"({s['non_empty_lines']} non-empty)"
    )
    langs = ", ".join(f"{k} ({v['files']} files / {v['lines']} lines)" for k, v in s["languages"].items())
    out.append(f"- **Languages**: {langs or 'None detected'}")
    out.append(
        f"- **Risk Signals**: {s['oversized_file_count']} files >= {s['oversized_file_threshold']} lines | "
        f"{s['long_func_count']} functions >= {s['long_func_threshold']} lines | "
        f"{s['global_state_signals_count']} global-state signals | "
        f"{s['cycle_count']} local import cycles | "
        f"{s['duplicate_block_groups']} duplicate block groups"
    )
    out.append("")

    out.append("## 1. Largest Files (God-File Candidates)")
    if report["largest_files"]:
        out.append("| File | Language | Lines | Non-Empty | Functions | Raw Imports |")
        out.append("| :--- | :--- | ---: | ---: | ---: | ---: |")
        for m in report["largest_files"]:
            flag = " **[OVER]**" if m["lines"] >= s["oversized_file_threshold"] else ""
            out.append(
                f"| `{m['file']}`{flag} | {m['lang']} | {m['lines']} | "
                f"{m['non_empty']} | {m['func_count']} | {m['import_count']} |"
            )
    else:
        out.append("_No source files found._")
    out.append("")

    out.append(f"## 2. Long Functions (>= {s['long_func_threshold']} lines)")
    if report["long_functions"]:
        out.append("| Location | Function | Lines | Params |")
        out.append("| :--- | :--- | ---: | ---: |")
        for fn in report["long_functions"]:
            params = str(fn["params"]) if fn["params"] is not None else "-"
            out.append(f"| `{fn['file']}:{fn['start']}-{fn['end']}` | `{fn['name']}` | {fn['lines']} | {params} |")
    else:
        out.append("_None exceeded threshold._")
    out.append("")

    out.append("## 3. Local Dependency Hubs & Cycles")
    if report["cycles"]:
        out.append("### Potential Circular Dependencies")
        for cyc in report["cycles"]:
            out.append("- " + " -> ".join(f"`{c}`" for c in cyc))
        out.append("")
    if report["top_fan_out"]:
        out.append("### Highest Fan-Out (Files Importing Many Local Modules)")
        for item in report["top_fan_out"][:10]:
            targets = ", ".join(f"`{t}`" for t in item["targets"])
            out.append(f"- `{item['file']}` imports **{item['local_imports']}** local modules: {targets}")
        out.append("")
    if report["top_fan_in"]:
        out.append("### Highest Fan-In (Most Depended-Upon Core Files)")
        for item in report["top_fan_in"][:10]:
            out.append(f"- `{item['file']}` is imported by **{item['imported_by']}** local files")
        out.append("")
    if not report["cycles"] and not report["top_fan_out"] and not report["top_fan_in"]:
        out.append("_No local module dependency edges resolved (single-file project or non-relative imports)._")
        out.append("")

    out.append("## 4. Global / Shared Mutable State Signals")
    if report["global_state_signals"]:
        for g in report["global_state_signals"]:
            out.append(f"- `{g['file']}:{g['line']}` — {g['signal']}")
    else:
        out.append("_No obvious global-state signals matched._")
    out.append("")

    out.append("## 5. Potential Duplicate Code Blocks (Copy-Paste Candidates)")
    if report["duplicate_blocks"]:
        for idx, dup in enumerate(report["duplicate_blocks"], start=1):
            locs = ", ".join(f"`{loc}`" for loc in dup["locations"])
            out.append(f"- Group #{idx} ({dup['count']} occurrences, >={dup['window_lines']} normalized lines): {locs}")
    else:
        out.append("_No significant duplicate blocks detected._")
    out.append("")

    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Language-agnostic static health & coupling scanner.")
    parser.add_argument("target", nargs="?", default=".", help="Project directory to scan (default: current directory)")
    parser.add_argument("--top", type=int, default=15, help="Max items per table (default: 15)")
    parser.add_argument("--max-file-lines", type=int, default=300, help="Oversized file threshold (default: 300)")
    parser.add_argument("--max-func-lines", type=int, default=60, help="Long function threshold (default: 60)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON instead of Markdown")
    args = parser.parse_args()

    root = Path(args.target)
    if not root.exists() or not root.is_dir():
        print(f"Error: target directory not found: {root}", file=sys.stderr)
        sys.exit(1)

    report = scan_project(root, args.max_file_lines, args.max_func_lines, args.top)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_markdown(report))


if __name__ == "__main__":
    main()
