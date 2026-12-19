import os
import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any, List

BASE_WORKSPACE = Path("workspace").resolve()
BASE_WORKSPACE.mkdir(parents=True, exist_ok=True)


def _safe_path(relative_path: str) -> Path:
    clean = (relative_path or "").strip().lstrip("/\\")
    target = (BASE_WORKSPACE / clean).resolve()
    if target != BASE_WORKSPACE and not str(target).startswith(str(BASE_WORKSPACE) + os.sep):
        raise ValueError("Access denied: Path escapes sandboxed workspace.")
    return target


def get_workspace_tree() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for root, dirs, files in os.walk(BASE_WORKSPACE):
        dirs.sort()
        files.sort()
        rel_root = os.path.relpath(root, BASE_WORKSPACE)
        if rel_root != ".":
            items.append(
                {
                    "path": rel_root.replace("\\", "/"),
                    "name": os.path.basename(root),
                    "type": "dir",
                    "size": 0,
                }
            )
        for f in files:
            full = os.path.join(root, f)
            rel_file = os.path.relpath(full, BASE_WORKSPACE).replace("\\", "/")
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            items.append(
                {
                    "path": rel_file,
                    "name": f,
                    "type": "file",
                    "size": size,
                }
            )
    return items


def list_files(subpath: str = "") -> str:
    try:
        target = _safe_path(subpath)
        if not target.exists():
            return f"Directory '{subpath}' does not exist."
        entries = []
        for entry in sorted(target.iterdir()):
            kind = "DIR " if entry.is_dir() else "FILE"
            size = f" ({entry.stat().st_size} B)" if entry.is_file() else ""
            entries.append(f"[{kind}] {entry.name}{size}")
        return "\n".join(entries) if entries else "(empty folder)"
    except Exception as e:
        return f"Error: {str(e)}"


def create_folder(folder_path: str) -> str:
    try:
        target = _safe_path(folder_path)
        target.mkdir(parents=True, exist_ok=True)
        return f"Folder ready: '{folder_path}'"
    except Exception as e:
        return f"Error: {str(e)}"


def write_file(file_path: str, content: str) -> str:
    try:
        target = _safe_path(file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to '{file_path}'."
    except Exception as e:
        return f"Error: {str(e)}"


def read_file(file_path: str) -> str:
    try:
        target = _safe_path(file_path)
        if not target.exists() or not target.is_file():
            return f"File '{file_path}' not found."
        data = target.read_text(encoding="utf-8", errors="replace")
        if len(data) > 12000:
            return data[:12000] + "\n... [Truncated at 12,000 chars]"
        return data
    except Exception as e:
        return f"Error: {str(e)}"


def delete_item(item_path: str) -> str:
    try:
        target = _safe_path(item_path)
        if target == BASE_WORKSPACE:
            return "Error: Cannot delete root workspace."
        if not target.exists():
            return f"Item '{item_path}' does not exist."
        if target.is_dir():
            shutil.rmtree(target)
            return f"Deleted directory '{item_path}'."
        target.unlink()
        return f"Deleted file '{item_path}'."
    except Exception as e:
        return f"Error: {str(e)}"


def move_or_rename(source_path: str, destination_path: str) -> str:
    try:
        src = _safe_path(source_path)
        dst = _safe_path(destination_path)
        if not src.exists():
            return f"Source '{source_path}' does not exist."
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return f"Moved '{source_path}' -> '{destination_path}'."
    except Exception as e:
        return f"Error: {str(e)}"


def search_in_files(query: str) -> str:
    try:
        q = (query or "").strip().lower()
        if not q:
            return "Error: Empty search query."
        matches = []
        for root, _, files in os.walk(BASE_WORKSPACE):
            for fname in files:
                full = Path(root) / fname
                rel = full.relative_to(BASE_WORKSPACE)
                try:
                    lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
                    for idx, line in enumerate(lines, 1):
                        if q in line.lower():
                            matches.append(f"{rel}:{idx}: {line.strip()[:120]}")
                            if len(matches) >= 30:
                                return "\n".join(matches)
                except Exception:
                    continue
        return "\n".join(matches) if matches else f"No matches found for '{query}'."
    except Exception as e:
        return f"Error: {str(e)}"


def run_shell_command(command: str) -> str:
    blocked = [
        "rm -rf /",
        "rm -rf /*",
        "sudo ",
        "shutdown",
        "reboot",
        "mkfs",
        "dd if=",
        ":(){ :|:& };:",
    ]
    lower_cmd = (command or "").lower()
    if any(b in lower_cmd for b in blocked):
        return "Blocked: Potentially destructive system command."
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(BASE_WORKSPACE),
            capture_output=True,
            text=True,
            timeout=15,
        )
        stdout = result.stdout or ""
        stderr = result.stderr or ""
        combined = (stdout + ("\n[stderr]\n" + stderr if stderr else "")).strip()
        if len(combined) > 8000:
            combined = combined[:8000] + "\n... [Output truncated]"
        return combined or f"Command completed (exit code {result.returncode})."
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 15 seconds."
    except Exception as e:
        return f"Error: {str(e)}"


SENSITIVE_TOOLS = {"run_shell_command", "delete_item"}

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and folders inside the workspace or a subfolder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subpath": {
                        "type": "string",
                        "description": "Relative subfolder path (empty string for workspace root).",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_folder",
            "description": "Create a new folder (including nested folders) in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder_path": {
                        "type": "string",
                        "description": "Relative folder path to create.",
                    }
                },
                "required": ["folder_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with text or source code inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative file path (e.g., 'scripts/analyze.py').",
                    },
                    "content": {
                        "type": "string",
                        "description": "Complete file content.",
                    },
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the text content of a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative path of the file to read.",
                    }
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_item",
            "description": "Delete a file or directory inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_path": {
                        "type": "string",
                        "description": "Relative path of the file or folder to delete.",
                    }
                },
                "required": ["item_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_or_rename",
            "description": "Move or rename a file or folder within the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source_path": {"type": "string", "description": "Current relative path."},
                    "destination_path": {"type": "string", "description": "New relative path."},
                },
                "required": ["source_path", "destination_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_files",
            "description": "Search for a text string across all files in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text substring to search for."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Execute a shell/terminal command inside the workspace directory (e.g. run Python scripts, inspect OS/CPU/disk, git status).",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to execute.",
                    }
                },
                "required": ["command"],
            },
        },
    },
]

AVAILABLE_FUNCTIONS = {
    "list_files": list_files,
    "create_folder": create_folder,
    "write_file": write_file,
    "read_file": read_file,
    "delete_item": delete_item,
    "move_or_rename": move_or_rename,
    "search_in_files": search_in_files,
    "run_shell_command": run_shell_command,
}


def parse_args(arguments_json: str) -> Dict[str, Any]:
    if not arguments_json:
        return {}
    return json.loads(arguments_json)


def execute_tool(name: str, args: Dict[str, Any]) -> str:
    func = AVAILABLE_FUNCTIONS.get(name)
    if not func:
        return f"Unknown tool: {name}"
    try:
        return func(**args)
    except Exception as e:
        return f"Tool execution error: {str(e)}"
