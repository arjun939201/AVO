import os
from pathlib import Path
from typing import List, Dict, Any
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from groq import Groq

from backend.tools import TOOLS_SCHEMA, execute_tool

load_dotenv()

app = FastAPI(title="Groq AI Computer Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
MODEL_NAME = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")


class ChatRequest(BaseModel):
    message: str
    history: List[Dict[str, Any]] = []


@app.get("/api/health")
def health_check():
    has_key = bool(os.getenv("GROQ_API_KEY"))
    return {"status": "ok", "groq_api_key_configured": has_key, "model": MODEL_NAME}


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GROQ_API_KEY is missing. Add it in Render Environment Variables or your local .env file.",
        )

    client = Groq(api_key=api_key)

    system_prompt = (
        "You are an AI Computer Operator Assistant. You execute user commands on the host machine "
        "inside a safe workspace folder using your tools (list_files, create_folder, write_file, "
        "read_file, run_shell_command). Always use tools when asked to create, inspect, organize, "
        "or run things, then report clearly what action you took."
    )

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for item in req.history[-10:]:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": req.message})

    tool_logs = []

    try:
        for _ in range(5):
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                tools=TOOLS_SCHEMA,
                tool_choice="auto",
                max_tokens=1024,
            )
            msg = response.choices[0].message

            if not msg.tool_calls:
                return {
                    "reply": msg.content or "Done.",
                    "tool_logs": tool_logs,
                }

            messages.append(
                {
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
            )

            for tc in msg.tool_calls:
                result = execute_tool(tc.function.name, tc.function.arguments)
                tool_logs.append(
                    {
                        "tool": tc.function.name,
                        "args": tc.function.arguments,
                        "output": result,
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    }
                )

        return {
            "reply": "Completed maximum tool execution steps.",
            "tool_logs": tool_logs,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
