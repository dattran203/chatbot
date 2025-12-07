# Student Handbook Support Chatbot

## Backend (FastAPI)

1. Create and fill `backend/.env` from `.env.example`.
2. Place your PDF at path set in `PDF_PATH` (default: `backend/data/student_handbook.pdf`).
3. Install and run:

```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

Endpoints:
- GET `/health`
- POST `/chat` { "message": string, "session_id"?: string }
- POST `/test-retriever` { "query": string, "k"?: number }
- POST `/reinitialize`

## Frontend (Vite + React + Tailwind)

```bash
cd frontend
npm i
npm run dev
```

Configure backend URL by creating `frontend/.env`:

```
VITE_API_BASE=http://localhost:8000
```

The floating chat bubble opens the chat; other tiles are decorative.



