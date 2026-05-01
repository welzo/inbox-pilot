# Inbox Pilot

AI-assisted Gmail cleanup — organized by sender.

## Quick Start

```bash
# 1. Services (run once, stay running in background)
brew services start postgresql@16
brew services start redis

# 2. Backend
cd ~/Documents/inbox-pilot/backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal tab)
cd ~/Documents/inbox-pilot/frontend
npm run dev
```

Open http://localhost:5173

---

Inbox Pilot helps you reduce inbox overload by aggregating your emails by sender,
surfacing high-importance messages, and enabling safe bulk cleanup actions.

**This is a Gmail assistant, not a Gmail replacement.**

## Features

- **Sender-centric inbox view** — see all your senders ranked by unread count
- **AI importance scoring** — priority badges highlight important senders
- **Bulk actions** — mark all read or delete all emails from a sender
- **Undo support** — 30-second undo window after any bulk action
- **Unsubscribe detection** — one-click to open unsubscribe links
- **Important emails view** — see your highest-priority emails across all senders

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌────────────┐
│   React     │────▶│   FastAPI   │────▶│ PostgreSQL │
│   (Vite)    │     │   Backend   │     └────────────┘
│  :5173      │     │   :8000     │────▶┌────────────┐
└─────────────┘     └─────────────┘     │   Redis    │
       │                   │            └────────────┘
       │                   │
   Vite proxy          Gmail API
   /api/* ──▶ :8000       (OAuth2)
```

- **Frontend** proxies all `/api/*` requests to the backend via Vite
- **Backend** handles Gmail OAuth2, syncs email metadata, scores importance
- **PostgreSQL** stores users, senders, and email metadata
- **Redis** stores temporary undo tokens (30-second TTL)

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- A Google Cloud project with Gmail API enabled

## Step 1: Gmail OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Navigate to **APIs & Services → Library**
4. Search for **Gmail API** and click **Enable**
5. Navigate to **APIs & Services → Credentials**
6. Click **Create Credentials → OAuth 2.0 Client ID**
7. Select **Web application** as the application type
8. Set the name to "Inbox Pilot" (or anything you like)
9. Under **Authorized redirect URIs**, add:
   ```
   http://localhost:5173/api/v1/auth/callback
   ```
10. Click **Create** and copy the **Client ID** and **Client Secret**

> **Important:** If you see a "Google hasn't verified this app" screen during
> login, click "Advanced" → "Go to Inbox Pilot (unsafe)". This is normal for
> development OAuth apps.

If your app is in "Testing" mode in Google Cloud Console, you must add your
Google account email under **OAuth consent screen → Test users**.

## Step 2: Configure Environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:
- `GOOGLE_CLIENT_ID` — from step 1
- `GOOGLE_CLIENT_SECRET` — from step 1
- `SECRET_KEY` — generate with: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`

Leave the other values as defaults for local development.

## Step 3: Run Locally

```bash
docker compose up --build
```

Wait for all services to start (you'll see "Application startup complete" from uvicorn).

Then open: **http://localhost:5173**

1. Click **Sign in with Google**
2. Authorize Gmail access
3. Click **Sync Inbox** to fetch your recent emails
4. Browse your sender list!

### Useful Commands

```bash
# View backend logs
docker compose logs backend -f

# Open a database shell
docker compose exec db psql -U inbox_pilot

# Run backend tests
docker compose exec backend pytest -v

# Stop everything
docker compose down

# Stop and delete all data
docker compose down -v
```

## Running Without Docker

If you prefer running services directly:

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Make sure PostgreSQL and Redis are running locally.
# Update DATABASE_URL and REDIS_URL in .env to use localhost instead of
# Docker service names (db → localhost, redis → localhost).

alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Deploying to AWS EC2

### 1. Launch an EC2 Instance
- AMI: Amazon Linux 2023 or Ubuntu 22.04
- Instance type: t3.small (or larger)
- Security group: allow inbound on ports 22 (SSH), 80 (HTTP), 443 (HTTPS)

### 2. Install Docker
```bash
# Amazon Linux 2023
sudo yum update -y
sudo yum install -y docker
sudo systemctl start docker
sudo systemctl enable docker
sudo usermod -aG docker ec2-user

# Install Docker Compose plugin
sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
```

### 3. Deploy the App
```bash
git clone <your-repo-url> inbox-pilot
cd inbox-pilot
cp .env.example .env
# Edit .env with production values:
#   - GOOGLE_REDIRECT_URI=http://your-ec2-public-ip/api/v1/auth/callback
#   - FRONTEND_URL=http://your-ec2-public-ip
#   - A strong SECRET_KEY

docker compose up -d --build
```

### 4. Update Google OAuth
Go back to Google Cloud Console → Credentials and add your EC2 public IP
to the authorized redirect URIs:
```
http://your-ec2-public-ip/api/v1/auth/callback
```

> **Production tip:** Use a domain name with HTTPS (via Let's Encrypt / nginx)
> instead of a raw IP for better security and cookie handling.

## Project Structure

```
inbox-pilot/
├── backend/
│   ├── app/
│   │   ├── api/v1/        # API endpoints (auth, senders, emails, sync)
│   │   ├── cache/          # Redis client and undo token cache
│   │   ├── db/             # SQLAlchemy engine and session
│   │   ├── models/         # Database models (User, Sender, EmailMessage)
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── services/       # Business logic (Gmail, sync, scoring)
│   │   ├── config.py       # Environment configuration
│   │   └── main.py         # FastAPI application entry point
│   ├── alembic/            # Database migrations
│   └── tests/              # Backend tests
├── frontend/
│   └── src/
│       ├── api/            # Axios API client functions
│       ├── components/     # Reusable UI components
│       ├── hooks/          # React Query hooks
│       ├── pages/          # Route page components
│       └── types/          # TypeScript type definitions
├── docker-compose.yml
└── .env.example
```

## Future Work

- **Privacy levels** — opt-in full email body analysis with user consent
- **Advanced AI scoring** — replace stub scorer with LLM (Gemini, OpenAI, Claude)
- **Background sync** — async task queue for non-blocking sync
- **Gmail filters** — auto-archive emails from muted senders
- **Topic clustering** — group emails by topic using embeddings
