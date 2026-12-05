# Lailu

Lailu is a personal AI assistant. This is **Phase 1**: a mobile-first chat interface
and a FastAPI backend with a temporary demo responder. No AI model, paid API or
external service is connected yet.

## Features (Phase 1)

- Responsive chat UI with Lailu branding, message bubbles, input, send button,
  typing indicator, and a "New conversation" button.
- Sidebar that becomes a drawer on small screens.
- `GET /api/health`: backend status.
- `POST /api/chat`: returns a clearly labelled demo response.
- Frontend is served by FastAPI from the same origin, so no CORS setup is needed.

## Project structure

```
my-ai-project/
├── backend/
│   ├── __init__.py              Makes backend a package
│   └── app/
│       ├── __init__.py          Package marker
│       ├── main.py              FastAPI app: routers and static frontend mount
│       ├── schemas.py           Pydantic request/response models
│       ├── core/
│       │   ├── __init__.py
│       │   └── config.py        Settings from environment variables
│       ├── routes/
│       │   ├── __init__.py
│       │   ├── health.py        GET /api/health
│       │   └── chat.py          POST /api/chat
│       └── services/
│           ├── __init__.py
│           └── chat_service.py  Chat logic; DemoProvider is the swap-in point
├── frontend/
│   ├── index.html               App shell
│   ├── css/styles.css           Dark, responsive styling
│   └── js/
│       ├── app.js               Bootstrap, events, sidebar, backend status
│       ├── api.js               fetch wrapper for the backend
│       └── chat.js              Message rendering and typing indicator
├── data/                        Reserved for future persistent memory (ignored by git)
├── documents/                   Reserved for future PDF uploads (ignored by git)
├── requirements.txt             Python dependencies
├── .env.example                 Template for environment settings (copy to .env)
├── .gitignore
└── hello.py                     Your original file, untouched
```

## Running on Android (Termux + Ubuntu)

Run these inside your Ubuntu PRoot environment. The project path is the
same one Acode uses.

```bash
cd /mnt/sdcard/Developer/my-ai-project

# One-time setup
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Start the server
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then open **http://127.0.0.1:8000** in your Android browser.

To stop the server, press `Ctrl+C`. To start it again later, run only the
`source .venv/bin/activate` and `uvicorn ...` lines.

If you see `Address already in use`, pick another port, e.g. `--port 8001`.

## Running on Ubuntu (desktop or server)

Same steps as above. Python 3.11+ is recommended.

## Checking the API

```bash
curl http://127.0.0.1:8000/api/health

curl -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello Lailu"}'
```

Interactive API docs are at **http://127.0.0.1:8000/docs**.

## Configuration

Settings come from environment variables. Copy the template if you want to change them:

```bash
cp .env.example .env
```

Variables read by the app:

| Variable        | Default       | Purpose                       |
|-----------------|---------------|-------------------------------|
| `LAILU_APP_NAME`| `Lailu`       | App name shown in API metadata |
| `LAILU_ENV`     | `development` | Environment label in `/api/health` |

`.env` is git-ignored. Never commit API keys. Future provider keys will be read
from environment variables on the backend only, and never sent to the browser.

## Testing

```bash
source .venv/bin/activate
python -m pytest   # added in a later step if test dependencies are installed
```

## Roadmap / extension points

| Future feature          | Where it plugs in                                         |
|-------------------------|-----------------------------------------------------------|
| AI provider integration | New class in `backend/app/services/` implementing `generate_reply`, selected in `chat_service.py` |
| Persistent memory       | `data/` folder plus a new `services/memory.py`            |
| PDF analysis            | `documents/` folder plus a new upload route               |
| Voice                   | Browser speech APIs in `frontend/js/`                     |
| Offline support         | Service worker added to `frontend/`                       |

## Git

Commit the project to your own GitHub repository from Termux, for example:

```bash
git add -A
git commit -m "Phase 1: Lailu chat UI and FastAPI backend"
git push
```

`.venv/`, `.env`, `data/*` and `documents/*` are excluded by `.gitignore`.
