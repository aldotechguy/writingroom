# WritingRoom

A secure platform for screenwriters to share works-in-progress (WIPs) with paying followers and invited producers.

## Tech Stack
- **Backend:** Python (FastAPI) on Cloudflare Containers
- **Database:** PostgreSQL (Supabase)
- **Testing:** `pytest` (Test-Driven Development)

## Getting Started

1. Copy `.env.example` to `.env` and fill in your Supabase `DATABASE_URL` and `JWT_SECRET`.
2. Sync dependencies:
   ```bash
   uv sync
   ```
3. Run tests:
   ```bash
   uv run pytest
   ```
