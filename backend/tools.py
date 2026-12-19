import os
import json
import subprocess
from pathlib import Path

BASE_WORKSPACE = Path("workspace").resolve()
BASE_WORKSPACE.mkdir(parents=True, exist_ok=True)


def _safe_path(relative_path: str) -> Path:
    target = (BASE_WORKSPACE / relative_path).resolve()
    if not str(target).startswith(str(BASE_WORKSPACE)):
        raise ValueError("Access denied: Path escapes sandboxed workspace.")
    return target


def list_files(subpath: str = "") -> str:
    try:
        target = _safe_path(subpath)
        if not target.exists():
            return f"Directory '{subpath}' does not exist."
        items = []
        for entry in sorted(target.iterdir()):
            kind = "DIR" if entry.is_dir() else "FILE"
            items.append(f"[{kind}] {entry.name}")
        return "\n".join(items) if items else "(empty folder)"
    except Exception as e:
        return f"Error: {str(e)}"


def create_folder(folder_path: str) -> str:
    try:
        target = _safe_path(folder_path)
        target.mkdir(parents=True, exist_ok=True)
        return f"Created folder: {folder_path}"
    except Exception as e:
        return f"Error: {str(e)}"


def write_file(file_path: str, content: str) -> str:
    try:
        target = _safe_path(file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Successfully wrote {len(content)} characters to '{file_path}'."
    except Exception as e:
        return f"Error: {str(e)}"


def read_file(file_path: str) -> str:
    try:
        target = _safe_path(file_path)
        if not target.exists() or not target.is_file():
            return f"File '{file_path}' not found."
        return target.read_text(encoding="utf-8")
    except Exception as e:
        return f"Error: {str(e)}"


def run_shell_command(command: str) -> str:
    blocked = ["rm -rf /", "sudo", "shutdown", "reboot", "mkfs", "dd if="]
    if any(b in command.lower() for b in blocked):
        return "Blocked unsafe system command."
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(BASE_WORKSPACE),
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = (result.stdout or "") + (result.stderr or "")
        return output.strip() or f"Command finished with exit code {result.returncode}."
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 10 seconds."
    except Exception as e:
        return f"Error: {str(e)}"


TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List all files and folders inside the workspace or a subfolder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subpath": {
                        "type": "string",
                        "description": "Relative subfolder path inside workspace (leave empty for root).",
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
            "description": "Create a new folder inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder_path": {
                        "type": "string",
                        "description": "Relative path of the folder to create.",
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
            "description": "Create or overwrite a text/code file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative file path (e.g. 'notes.txt' or 'app/hello.py').",
                    },
                    "content": {
                        "type": "string",
                        "description": "Full text content to write into the file.",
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
            "description": "Read the contents of a file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Relative file path to read.",
                    }
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Execute a terminal/shell command inside the workspace directory (e.g., run a python script, check system info, list files).",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to run inside workspace.",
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
    "run_shell_command": run_shell_command,
}


def execute_tool(name: str, arguments_json: str) -> str:
    func = AVAILABLE_FUNCTIONS.get(name)
    if not func:
        return f"Unknown tool: {name}"
    try:
        args = json.loads(arguments_json) if arguments_json else {}
        return func(**args)
    except Exception as e:
        return f"Tool execution error: {str(e)}"
