# Votex online voting system

Votex is a small FastAPI application with a browser-based frontend. It uses the
existing SQLite schema for users, elections, candidates, and ballots.

This is a demo/starting point, not a certified election system. Do not use it
for legally binding or high-stakes elections without an independent security,
privacy, accessibility, and operational review.

## Development demo

Seed fictional development accounts, an active election, and a completed
sample election with fictional ballots and results:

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

The development seed creates demo accounts. Voter registration is available for
an existing organization slug. Password verification accepts Argon2 or bcrypt
hashes. Signed-in members of an election's organization can view its aggregate
results only after it is marked `closed`; turnout is calculated from eligible
voter records.

## Deploy a free demo on Render

The included `render.yaml` creates a free Docker web service. In Render, choose
**New → Blueprint**, connect this repository, and deploy. The service URL serves
both the frontend and API; API documentation is at `/docs`.

This Blueprint seeds fictional demo accounts and uses SQLite on ephemeral
storage. Free services can sleep, and their local data can be lost on restart or
redeploy. Use only the documented demo credentials and fictional data—never
real voters, passwords, or elections. For persistent data or any real election,
configure a managed database and obtain an independent security and operational
review first.

## Included functionality

- Login using an existing account.
- Browse all elections and approved candidates for the user's organization.
- View candidate biographies and manifestos, plus aggregate results and turnout
  for closed elections.
- Submit one ballot per voter per election while the election is active and
  within its configured time window.

The supplied SQLite database is intentionally not included in the source ZIP:
it contains account and ballot records. Keep it private and make a backup before
testing ballot submission. The supplied schema links each ballot to its voter,
so it does not provide a secret-ballot guarantee.
