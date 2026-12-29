# Demo Video Recording Checklist

- [ ] **Terminal Preparation**: Open PowerShell in `c:\Users\Siddhi\shramii-voice-agent`, activate `.venv` (`.\.venv\Scripts\Activate.ps1`), clear terminal (`cls`), and increase font size for readability.
- [ ] **Docker Desktop Startup**: Ensure Docker Desktop is running and start containers (`docker compose up -d`).
- [ ] **PostgreSQL & MongoDB Health Check**: Run `docker compose ps` and confirm both `shramii-postgres` and `shramii-mongodb` show `Up`.
- [ ] **Environment Variable Check (No Secrets Printed)**:
  ```powershell
  .\.venv\Scripts\python.exe -c "import os; from dotenv import load_dotenv; load_dotenv(); print({k: bool(os.getenv(k)) for k in ['GOOGLE_API_KEY','DATABASE_URL','MONGODB_URI','LANGSMITH_TRACING','LANGSMITH_API_KEY']})"
  ```
- [ ] **Test Run**: Run `.\.venv\Scripts\python.exe -m pytest tests/ -v` and confirm all 76 tests pass.
- [ ] **Successful Demo**: Run `python demo.py` with `1` + complete details (`10 AM - 12 PM`) and show `confirmed` + `T001`.
- [ ] **Human-Review Demo**: Run `python demo.py` with incomplete/ambiguous details and show `human_review` + `HumanReviewTicket`.
- [ ] **RAG Demo**: Show one supported `price_list.md` answer and one unsupported chiller question escalating to human review.
- [ ] **LangSmith Trace Verification**: Open LangSmith UI (`sharmii_voice_agent`) and confirm both a successful trace and an escalated trace are visible.
- [ ] **Screen Recording Settings**: Record at 1080p (1920x1080), 30 fps, hiding `.env` and any browser tabs with API keys.
- [ ] **Audio & Microphone Check**: Record a 5-second test clip to verify clear voice levels and no background echo.
- [ ] **Video Review**: Watch the full ~3-minute recording to confirm legible text, clear narration, and no exposed credentials.
- [ ] **Final Upload & Link Verification**: Upload video and verify the shareable link opens in an incognito browser window.
