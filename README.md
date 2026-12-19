# Groq AI Computer Operator Pro

A full-stack, agentic AI Computer Operator powered by **Groq** (`llama-3.3-70b-versatile` & `llama-3.1-8b-instant`) with real-time file explorer, live file previewer, SQLite persistent session history, human-in-the-loop safety approval mode, and multi-step tool execution.

## Features
- **Agentic Tool Loop:** Automatically plans and chains up to 8 tool calls (`list_files`, `create_folder`, `write_file`, `read_file`, `delete_item`, `move_or_rename`, `search_in_files`, `run_shell_command`).
- **Human-in-the-Loop Safety Mode:** Toggle **Safe Approval Mode** in the header so shell commands and deletions pause for your explicit `Approve / Reject` click before execution.
- **Live Workspace Explorer & Previewer:** Browse folders, inspect generated code/files in real time, and download any file or the entire workspace as a `.zip`.
- **Persistent Chat History:** Conversations are stored locally in SQLite (`operator.db`).
- **Cloud & Local Ready:** Includes `render.yaml`, `runtime.txt` (`python-3.11.9`), and unpinned `requirements.txt` for zero-error Render deployment.

## Deploy to Render (Web Service)
1. Push this repository to GitHub.
2. Open [Render Dashboard](https://dashboard.render.com) -> **New +** -> **Web Service** (or **Blueprint** using `render.yaml`).
3. Configure:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
4. Add Environment Variable:
   - `GROQ_API_KEY` = `gsk_your_actual_groq_api_key`
   - `PYTHON_VERSION` = `3.11.9`

## Run Locally on Your PC
```bash
pip install -r requirements.txt
export GROQ_API_KEY="gsk_your_api_key"
uvicorn backend.main:app --reload
```
Visit `http://127.0.0.1:8000`.
