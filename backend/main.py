import io
import os
import uuid
import zipfile
from pathlib import Path
from typing import List, Dict, Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from groq import Groq
from pydantic import BaseModel

from backend.database import init_db, save_message, get_history, clear_history
from backend.tools import (
    BASE_WORKSPACE,
    SENSITIVE_TOOLS,
    TOOLS_SCHEMA,
    _safe_path,
    execute_tool,
    get_workspace_tree,
    parse_args,
)

load_dotenv()
init_db()

app = FastAPI(title="Groq AI Computer Operator Pro")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
DEFAULT_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# In-memory store for paused human-in-the-loop agent runs
PENDING_APPROVALS: Dict[str, Dict[str, Any]] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"
    model: str = DEFAULT_MODEL
    safe_mode: bool = True


class ApprovalRequest(BaseModel):
    approval_id: str
    approved: bool


def _system_prompt() -> str:
    return (
        "You are Groq Computer Operator Pro, an elite autonomous AI system operator. "
        "You execute user instructions inside a sandboxed workspace directory using your tools: "
        "list_files, create_folder, write_file, read_file, delete_item, move_or_rename, "
        "search_in_files, and run_shell_command. "
        "Always inspect or create files directly using tools when asked, verify your work, "
        "and provide a concise, structured summary of what you executed."
    )


def _run_agent_loop(
    client: Groq,
    model: str,
    session_id: str,
    messages: List[Dict[str, Any]],
    tool_logs: List[Dict[str, Any]],
    safe_mode: bool,
) -> Dict[str, Any]:
    for _ in range(8):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS_SCHEMA,
            tool_choice="auto",
            max_tokens=2048,
        )
        msg = response.choices[0].message

        if not msg.tool_calls:
            reply_text = msg.content or "Task completed."
            save_message(session_id, "assistant", reply_text, tool_logs)
            return {
                "status": "completed",
                "reply": reply_text,
                "tool_logs": tool_logs,
            }

        assistant_msg = {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        }
        messages.append(assistant_msg)

        for idx, tc in enumerate(msg.tool_calls):
            tool_name = tc.function.name
            try:
                args = parse_args(tc.function.arguments)
            except Exception as e:
                args = {}
                result = f"Invalid JSON arguments: {e}"
                tool_logs.append({"tool": tool_name, "args": tc.function.arguments, "output": result})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
                continue

            if safe_mode and tool_name in SENSITIVE_TOOLS:
                approval_id = str(uuid.uuid4())
                remaining_calls = msg.tool_calls[idx + 1 :]
                PENDING_APPROVALS[approval_id] = {
                    "session_id": session_id,
                    "model": model,
                    "safe_mode": safe_mode,
                    "messages": messages,
                    "tool_logs": tool_logs,
                    "current_call": {
                        "id": tc.id,
                        "name": tool_name,
                        "args": args,
                        "raw_args": tc.function.arguments,
                    },
                    "remaining_calls": [
                        {
                            "id": rtc.id,
                            "name": rtc.function.name,
                            "raw_args": rtc.function.arguments,
                        }
                        for rtc in remaining_calls
                    ],
                }
                return {
                    "status": "approval_required",
                    "approval_id": approval_id,
                    "pending_tool": {
                        "name": tool_name,
                        "args": args,
                    },
                    "tool_logs": tool_logs,
                }

            result = execute_tool(tool_name, args)
            tool_logs.append({"tool": tool_name, "args": args, "output": result})
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    reply_text = "Reached maximum autonomous step limit (8 steps)."
    save_message(session_id, "assistant", reply_text, tool_logs)
    return {"status": "completed", "reply": reply_text, "tool_logs": tool_logs}


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "groq_api_key_configured": bool(os.getenv("GROQ_API_KEY")),
        "default_model": DEFAULT_MODEL,
        "available_models": [
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "mixtral-8x7b-32768",
        ],
    }


@app.get("/api/history")
def fetch_history(session_id: str = Query("default")):
    return {"messages": get_history(session_id)}


@app.delete("/api/history")
def delete_history(session_id: str = Query("default")):
    clear_history(session_id)
    return {"status": "cleared"}


@app.get("/api/workspace")
def list_workspace():
    return {"items": get_workspace_tree()}


@app.get("/api/workspace/file")
def read_workspace_file(path: str = Query(...)):
    try:
        target = _safe_path(path)
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        content = target.read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": content}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/workspace/download")
def download_workspace_zip(path: Optional[str] = Query(None)):
    if path:
        try:
            target = _safe_path(path)
            if not target.exists() or not target.is_file():
                raise HTTPException(status_code=404, detail="File not found")
            return FileResponse(str(target), filename=target.name)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(BASE_WORKSPACE):
            for fname in files:
                full = os.path.join(root, fname)
                arc = os.path.relpath(full, BASE_WORKSPACE)
                zf.write(full, arc)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=workspace-export.zip"},
    )


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GROQ_API_KEY is not configured. Set it in Render Environment Variables or local .env.",
        )

    save_message(req.session_id, "user", req.message, [])
    past = get_history(req.session_id, limit=12)

    messages: List[Dict[str, Any]] = [{"role": "system", "content": _system_prompt()}]
    for item in past:
        messages.append({"role": item["role"], "content": item["content"]})

    client = Groq(api_key=api_key)
    try:
        return _run_agent_loop(
            client=client,
            model=req.model,
            session_id=req.session_id,
            messages=messages,
            tool_logs=[],
            safe_mode=req.safe_mode,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/approve")
def approve_tool(req: ApprovalRequest):
    state = PENDING_APPROVALS.pop(req.approval_id, None)
    if not state:
        raise HTTPException(status_code=404, detail="Approval request expired or not found.")

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY is not configured.")

    messages = state["messages"]
    tool_logs = state["tool_logs"]
    curr = state["current_call"]

    if req.approved:
        result = execute_tool(curr["name"], curr["args"])
    else:
        result = "User rejected execution of this sensitive command."

    tool_logs.append({"tool": curr["name"], "args": curr["args"], "output": result})
    messages.append({"role": "tool", "tool_call_id": curr["id"], "content": result})

    for rem in state["remaining_calls"]:
        try:
            r_args = parse_args(rem["raw_args"])
            r_out = execute_tool(rem["name"], r_args)
        except Exception as e:
            r_args = rem["raw_args"]
            r_out = f"Error: {e}"
        tool_logs.append({"tool": rem["name"], "args": r_args, "output": r_out})
        messages.append({"role": "tool", "tool_call_id": rem["id"], "content": r_out})

    client = Groq(api_key=api_key)
    try:
        return _run_agent_loop(
            client=client,
            model=state["model"],
            session_id=state["session_id"],
            messages=messages,
            tool_logs=tool_logs,
            safe_mode=state["safe_mode"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
