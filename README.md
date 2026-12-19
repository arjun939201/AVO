# Groq AI Computer Assistant (Agentic Tool-Calling Prototype)

A FastAPI + Web Chat AI Assistant powered by **Groq** (`llama-3.3-70b-versatile`) with an agentic tool-calling loop that executes file, folder, and command operations inside a safe sandboxed `workspace/` directory.

## Important Architecture Note (Cloud vs. Local)
- **When deployed on Render:** Render runs your app on a remote Linux cloud server. Therefore, commands executed by the AI operate on Render's server `workspace/` folder (not your personal home PC).
- **To control your own personal computer:** Clone this exact repository to your Windows/Mac/Linux laptop and run it locally!

## Deploy to Render (Web Service)
1. Upload this repository to GitHub.
2. Go to [Render Dashboard](https://dashboard.render.com) -> **New +** -> **Web Service**.
3. Connect your GitHub repository.
4. Configure the settings:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
5. Add Environment Variable:
   - **Key:** `GROQ_API_KEY`
   - **Value:** `gsk_your_actual_groq_api_key`
   - *(Optional)* **Key:** `PYTHON_VERSION` | **Value:** `3.11.9`
6. Click **Deploy Web Service**.

## Run Locally on Your Computer
```bash
pip install -r requirements.txt
export GROQ_API_KEY="gsk_your_api_key"   # On Windows CMD: set GROQ_API_KEY=gsk_your_api_key
uvicorn backend.main:app --reload
```
Open `http://127.0.0.1:8000` in your browser.
