# Votex online voting system

Votex is a small FastAPI application with a browser-based frontend. It uses the
existing SQLite schema for users, elections, candidates, and ballots.

This is a demo/starting point, not a certified election system. Do not use it
for legally binding or high-stakes elections without an independent security,
privacy, accessibility, and operational review.

## Development demo

Seed fictional development accounts and elections:

```powershell
cd backend
python -m app.seed
```

The development password is `DemoOnly!2026`. Demo accounts include:

- `admin@votex-demo.com` — super administrator
- `officer@votex-demo.com` — election officer
- `candidate@votex-demo.com` — candidate
- `voter01@votex-demo.com` through `voter20@votex-demo.com` — voters

Never use the demo credentials outside a local development environment.

## Run locally

1. Create a virtual environment and install dependencies:

   ```powershell
   cd online-voting-system
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy the supplied `votex.db` into `online-voting-system\backend\`, or set
   `DATABASE_URL` to its absolute SQLite path. The app expects the schema in the
   supplied database; it does not create or migrate tables automatically.

3. Copy `.env.example` to `.env` and set `JWT_SECRET_KEY` to a long random value.
   For example:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Apply the one-vote-per-election database constraint:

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

Accounts must already exist in the database; user registration is intentionally
not exposed. Password verification accepts Argon2 or bcrypt hashes. Election
results are only available to election officers and super administrators after
an election is marked `closed`.

## Included functionality

- Login using an existing account.
- Browse elections and approved candidates.
- Submit one ballot per voter per election while the election is active and
  within its configured time window.
- View aggregate results for closed elections with an authorized account.

The supplied SQLite database is intentionally not included in the source ZIP:
it contains account and ballot records. Keep it private and make a backup before
testing ballot submission. The supplied schema links each ballot to its voter,
so it does not provide a secret-ballot guarantee.
