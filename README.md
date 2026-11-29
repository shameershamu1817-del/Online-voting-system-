# Votex online voting system

Votex is a small FastAPI application with a browser-based frontend. It uses the
existing SQLite schema for users, elections, candidates, and ballots.

This is a demo/starting point, not a certified election system. Do not use it
for legally binding or high-stakes elections without an independent security,
privacy, accessibility, and operational review.

## Development setup

Seed the development organization and administrator accounts:

```powershell
cd backend
python -m app.seed
```

The development password is `DemoOnly!2026`. Development accounts include:

- `admin@votex-demo.com` — super administrator
- `officer@votex-demo.com` — election officer

Never use the demo credentials outside a local development environment.
The seed does not create elections, candidates, voters, ballots, or results.

## Run locally

1. Create a virtual environment and install dependencies:

   ```powershell
   cd online-voting-system
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Set `DATABASE_URL` to the database you intend to use. The application creates
   missing tables and applies additive migrations at startup.

3. Copy `.env.example` to `.env` and set `JWT_SECRET_KEY` to a long random value.
   For example:

   ```powershell
   Copy-Item .env.example .env
   ```

4. To apply migrations explicitly before starting the server:

   ```powershell
   cd backend
   ..\.venv\Scripts\python.exe -m app.migrate
   ```

5. Start the server:

   ```powershell
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

6. Open <http://127.0.0.1:8000>. API documentation is at
   <http://127.0.0.1:8000/docs>.

Voter registration is available for an existing organization slug. Election
officers can add candidates to a draft, review, or scheduled election, upload
JPEG/PNG/WebP photos and optional symbol images (up to 2 MB each), and assign
symbols that are unique within that election. Candidate images are stored as
binary data on the candidate row in the configured database. Existing vote
records prevent candidate deletion, and candidate details lock when voting
starts. Aggregate results become available only after the election officer
publishes them.

## Deploy a free demo on Render

The included `render.yaml` creates a free Docker web service. In Render, choose
**New → Blueprint**, connect this repository, and deploy. The service URL serves
both the frontend and API; API documentation is at `/docs`.

This Blueprint uses SQLite in the container without a persistent disk. Data,
including candidate photos and ballots, can be lost on restart or redeploy.
Do not use this configuration for real voters or elections. Configure durable
database/storage and obtain an independent security, privacy, accessibility,
and operational review before using the system for a college election.

## Included functionality

- Login using an existing account.
- Browse elections and approved candidate profiles, including photos, symbols,
  department/class, biographies, and manifestos.
- Manage candidates through the election-office panel, including approval,
  editing, removal before voting, and image uploads.
- View bar and pie charts based on actual ballot counts only after results are
  officially published.
- Submit one ballot per voter per election while the election is active and
  within its configured time window.

The supplied SQLite database is intentionally not included in the source ZIP:
it contains account and ballot records. Keep it private and make a backup before
testing ballot submission. The supplied schema links each ballot to its voter,
so it does not provide a secret-ballot guarantee.
