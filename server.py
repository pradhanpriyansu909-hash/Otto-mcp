from __future__ import annotations

import ast
import json
import math
import operator
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup
from fastmcp import FastMCP

mcp = FastMCP("All-in-One Assistant MCP")

# All file operations are restricted to this folder.
WORKSPACE = Path(os.getenv("MCP_WORKSPACE", "./workspace")).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

MAX_FILE_BYTES = 1_000_000
MAX_SEARCH_RESULTS = 8


def safe_path(relative_path: str) -> Path:
    """Resolve a user path and prevent access outside the MCP workspace."""
    candidate = (WORKSPACE / relative_path).resolve()
    if candidate != WORKSPACE and WORKSPACE not in candidate.parents:
        raise ValueError("Path must stay inside the MCP workspace.")
    return candidate


# -------------------- Calculator --------------------

_ALLOWED_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_math(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        left, right = _eval_math(node.left), _eval_math(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent is too large.")
        result = _ALLOWED_BINOPS[type(node.op)](left, right)
        if not math.isfinite(float(result)):
            raise ValueError("Result is not finite.")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
        return _ALLOWED_UNARYOPS[type(node.op)](_eval_math(node.operand))
    raise ValueError("Only basic arithmetic is allowed: +, -, *, /, //, %, **.")


@mcp.tool
def calculate(expression: str) -> float:
    """Safely calculate a basic arithmetic expression, e.g. '(12 + 8) * 3 / 2'."""
    if len(expression) > 200:
        raise ValueError("Expression is too long.")
    tree = ast.parse(expression, mode="eval")
    return _eval_math(tree)


# -------------------- Web search --------------------

@mcp.tool
async def web_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the public web using DuckDuckGo and return result titles, URLs, and snippets."""
    if not query.strip():
        raise ValueError("Search query cannot be empty.")
    limit = max(1, min(int(max_results), MAX_SEARCH_RESULTS))
    url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query[:300])
    headers = {"User-Agent": "Mozilla/5.0 (compatible; AllInOneMCP/1.0)"}
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as client:
        response = await client.get(url)
        response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    results = []
    for item in soup.select(".result"):
        link = item.select_one(".result__a")
        snippet = item.select_one(".result__snippet")
        if not link:
            continue
        results.append({
            "title": link.get_text(" ", strip=True),
            "url": link.get("href", ""),
            "snippet": snippet.get_text(" ", strip=True) if snippet else "",
        })
        if len(results) >= limit:
            break
    return results


# -------------------- Workspace file tools --------------------

@mcp.tool
def list_files(folder: str = ".") -> list[dict[str, Any]]:
    """List files and folders inside the server workspace. Does not show hidden files."""
    path = safe_path(folder)
    if not path.exists() or not path.is_dir():
        raise ValueError("Folder does not exist.")
    entries = []
    for item in sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if item.name.startswith("."):
            continue
        entries.append({
            "name": item.name,
            "type": "folder" if item.is_dir() else "file",
            "size_bytes": item.stat().st_size if item.is_file() else None,
        })
    return entries


@mcp.tool
def read_file(path: str) -> str:
    """Read a UTF-8 text file from inside the server workspace (maximum 1 MB)."""
    target = safe_path(path)
    if not target.exists() or not target.is_file():
        raise ValueError("File does not exist.")
    if target.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("File is larger than the 1 MB limit.")
    return target.read_text(encoding="utf-8")


@mcp.tool
def write_file(path: str, content: str, overwrite: bool = False) -> str:
    """Create a UTF-8 text file in the workspace. Existing files are protected unless overwrite=true."""
    target = safe_path(path)
    if target.exists() and not overwrite:
        raise ValueError("File already exists. Set overwrite=true to replace it.")
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError("Content is larger than the 1 MB limit.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Saved {path} ({target.stat().st_size} bytes)."


@mcp.tool
def search_in_files(query: str, folder: str = ".") -> list[dict[str, str]]:
    """Find matching text in UTF-8 text files inside the workspace."""
    if not query:
        raise ValueError("Query cannot be empty.")
    root = safe_path(folder)
    if not root.is_dir():
        raise ValueError("Folder does not exist.")
    matches = []
    for file in root.rglob("*"):
        if not file.is_file() or any(part.startswith(".") for part in file.relative_to(WORKSPACE).parts):
            continue
        try:
            if file.stat().st_size > MAX_FILE_BYTES:
                continue
            lines = file.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(lines, 1):
            if query.casefold() in line.casefold():
                matches.append({
                    "file": str(file.relative_to(WORKSPACE)),
                    "line": str(number),
                    "text": line[:500],
                })
                if len(matches) >= 100:
                    return matches
    return matches


# -------------------- Utilities --------------------

@mcp.tool
def current_time() -> dict[str, str]:
    """Return the current UTC date and time in ISO 8601 format."""
    now = datetime.now(timezone.utc)
    return {"utc": now.isoformat(), "date": now.date().isoformat()}


@mcp.tool
def convert_units(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    """Convert common length, mass, and temperature units."""
    units = {
        "m": ("length", 1.0), "km": ("length", 1000.0),
        "cm": ("length", 0.01), "mm": ("length", 0.001),
        "mi": ("length", 1609.344), "ft": ("length", 0.3048),
        "in": ("length", 0.0254),
        "kg": ("mass", 1.0), "g": ("mass", 0.001),
        "lb": ("mass", 0.45359237), "oz": ("mass", 0.028349523125),
    }
    a, b = from_unit.lower(), to_unit.lower()
    if a in ("c", "f", "k") and b in ("c", "f", "k"):
        celsius = value if a == "c" else (value - 32) * 5 / 9 if a == "f" else value - 273.15
        result = celsius if b == "c" else celsius * 9 / 5 + 32 if b == "f" else celsius + 273.15
    else:
        if a not in units or b not in units or units[a][0] != units[b][0]:
            raise ValueError("Unsupported or incompatible units. Examples: km to mi, kg to lb, C to F.")
        result = value * units[a][1] / units[b][1]
    return {"value": value, "from": from_unit, "to": to_unit, "result": result}


@mcp.tool
def make_json_valid(text: str) -> dict[str, Any]:
    """Parse and validate a JSON string, returning the parsed value or a clear error."""
    try:
        return {"valid": True, "data": json.loads(text)}
    except json.JSONDecodeError as exc:
        return {"valid": False, "error": f"{exc.msg} at line {exc.lineno}, column {exc.colno}"}


@mcp.tool
def word_count(text: str) -> dict[str, int]:
    """Count words, characters, and lines in a text."""
    return {
        "words": len(re.findall(r"\b[\w'-]+\b", text)),
        "characters": len(text),
        "lines": 0 if not text else len(text.splitlines()),
    }


# -------------------- Resources and prompts --------------------

@mcp.resource("server://info")
def server_info() -> dict[str, str]:
    """Basic information about this MCP server and its workspace."""
    return {
        "name": "All-in-One Assistant MCP",
        "framework": "FastMCP",
        "workspace": str(WORKSPACE),
        "features": "calculator, web search, workspace files, time, unit conversion, JSON validation, word count",
    }


@mcp.prompt
def explain_simply(topic: str, level: str = "beginner") -> str:
    """Create a prompt asking an AI assistant to explain a topic clearly."""
    return f"Explain {topic} at a {level} level. Use simple language, examples, and a short summary."


@mcp.prompt
def study_plan(subject: str, available_time: str = "2 hours") -> str:
    """Create a practical study-plan prompt for a subject."""
    return (
        f"Create a realistic study plan for {subject} using {available_time}. "
        "Break it into focused sessions with short breaks and a quick revision at the end."
    )


if __name__ == "__main__":
    # FastMCP's HTTP transport exposes the MCP endpoint at /mcp.
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
    )
