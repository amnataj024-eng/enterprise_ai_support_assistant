# Enterprise AI Customer Support Assistant

A production-ready customer support chatbot. FastAPI backend, Groq LLM,
and a clean vanilla HTML/CSS/JS chat interface served from the same server
(so there are no CORS issues).

## Features

- Enterprise chat UI: Enter to send, Shift+Enter for a new line, typing indicator,
  Markdown rendering (lists, bold, code blocks, links), responsive layout
- **New session** button that clears the chat and the assistant's memory
- Multi-turn memory: the browser keeps the conversation and sends it with each
  request (last 40 messages are used); it survives a page refresh within the tab
- Professional support persona in `app/prompts.py` (polite, concise,
  solution-oriented, asks clarifying questions, never invents order data)
- Error handling with clear messages and correct status codes
- API key loaded from `.env`; the server still starts without one and explains
  what to do

## Project structure

```
enterprise-ai-support-assistant/
├── app/
│   ├── main.py        # FastAPI app, routes, error handlers
│   ├── llm.py         # Groq call + mapping of SDK errors to HTTP errors
│   ├── prompts.py     # System prompt (the AI persona)
│   ├── schemas.py     # Request/response validation
│   ├── config.py      # .env loading and settings
│   └── errors.py      # ChatError type
├── static/
│   ├── css/style.css
│   └── js/app.js
├── templates/index.html
├── tests/test_api.py  # Pytest suite (Groq is mocked)
├── run.py             # python run.py
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── .gitignore
```

## Setup

You need Python 3.10 or newer and a free Groq API key from https://console.groq.com/keys.

**Windows (PowerShell)**

```powershell
cd enterprise-ai-support-assistant
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

If PowerShell blocks the activate script, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.

**macOS / Linux**

```bash
cd enterprise-ai-support-assistant
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` and replace `your_groq_api_key_here` with your real key.

## Run

```bash
uvicorn app.main:app --reload
```

(or `python run.py`), then open http://127.0.0.1:8000

Interactive API docs are at http://127.0.0.1:8000/docs.

## API

| Method | Path          | Description                                  |
|--------|---------------|----------------------------------------------|
| GET    | `/`           | Chat UI                                      |
| GET    | `/api/health` | `{status, api_key_configured, model}`        |
| POST   | `/chat`       | Send a message, get the assistant's reply    |

`POST /chat` body:

```json
{
  "message": "My order hasn't arrived.",
  "history": [
    {"role": "user", "content": "Hi"},
    {"role": "assistant", "content": "Hello! How can I help?"}
  ]
}
```

Success: `{"reply": "...", "model": "llama-3.3-70b-versatile"}`
Error: `{"error": "Human-readable message", "code": "machine_code"}`

## Error handling

| Situation                       | HTTP | `code`            |
|---------------------------------|------|-------------------|
| Empty / whitespace / too long   | 400  | `invalid_request` |
| API key missing or placeholder  | 503  | `missing_api_key` |
| API key rejected by Groq        | 401  | `invalid_api_key` |
| Rate limit (sets `Retry-After`) | 429  | `rate_limited`    |
| Groq timeout                    | 504  | `timeout`         |
| Network failure to Groq         | 503  | `network_error`   |
| Unknown model name              | 502  | `model_not_found` |
| Other Groq / empty response     | 502  | `upstream_error`, `empty_response` |
| Unexpected server error         | 500  | `internal_error`  |

The frontend shows each message in a dismissible alert, and returns your text
to the input box if a request fails, so nothing you typed is lost.

## Configuration (`.env`)

| Variable               | Default                   | Purpose                     |
|------------------------|---------------------------|-----------------------------|
| `GROQ_API_KEY`         | (required)                | Your Groq key               |
| `GROQ_MODEL`           | `llama-3.3-70b-versatile` | Use `llama-3.1-8b-instant` for faster, cheaper replies |
| `GROQ_TIMEOUT_SECONDS` | `30`                      | Per-request timeout         |
| `GROQ_MAX_TOKENS`      | `1024`                    | Max reply length            |

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

The tests use a fake Groq client, so they need no API key or internet access.

## Customizing

- **Persona:** edit `SYSTEM_PROMPT` in `app/prompts.py` (add your company name,
  return policy, support hours, escalation contacts).
- **Look and feel:** colors and fonts are CSS variables at the top of `static/css/style.css`.
- **Starter questions:** the `STARTERS` list at the top of `static/js/app.js`.

## Production notes

- Run without `--reload`, e.g. `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2`,
  behind a reverse proxy (Nginx, Caddy) that provides HTTPS.
- Add authentication and per-user rate limiting before exposing it publicly,
  otherwise anyone who finds the URL can spend your Groq quota.
- Never commit `.env`. It is already in `.gitignore`.
