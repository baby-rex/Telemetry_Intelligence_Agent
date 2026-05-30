# Assessment submission guide

## 1. GitHub (public repo)

From the project root:

```bash
cd /Users/tanmayjaipuriar/Projects/telemetry-intelligence-agent

# One-time: log in to GitHub
gh auth login
# Choose: GitHub.com → HTTPS → Login with browser

# Create public repo and push (change name if taken)
gh repo create telemetry-intelligence-agent --public --source=. --remote=origin --push
```

If the repo name exists, use e.g. `telemetry-intelligence-agent-tanmay`.

**Or manually:**

1. Open https://github.com/new → name `telemetry-intelligence-agent` → **Public** → Create (no README).
2. Then:

```bash
git remote add origin https://github.com/YOUR_USERNAME/telemetry-intelligence-agent.git
git branch -M main
git push -u origin main
```

Grant access to reviewers if private: `jas34`, `jozzy`.

**Do not commit:** `.env`, `env` (contains secrets). Already in `.gitignore`.

---

## 2. Docker image for Google Drive

### Install Docker Desktop (if needed)

Download: https://www.docker.com/products/docker-desktop/

### Build image

```bash
cd /Users/tanmayjaipuriar/Projects/telemetry-intelligence-agent
docker build -t telemetry-agent:latest .
```

### Test run

Import Mongo on host first (`./scripts/import_dataset.sh`), then:

```bash
docker run -it \
  --env MONGO_URI=mongodb://host.docker.internal:27017/telemetry \
  --env LLM_API_KEY=your-key \
  --env LLM_BASE_URL=https://api.groq.com/openai/v1 \
  --env LLM_MODEL=llama-3.3-70b-versatile \
  telemetry-agent:latest
```

### Export tarball for Google Drive

```bash
docker save telemetry-agent:latest -o telemetry-agent.tar
ls -lh telemetry-agent.tar
```

Upload `telemetry-agent.tar` to the Google Drive folder from the assessment email.

---

## 3. Screen recording

Record (~5–10 min):

1. Show Mongo import (`./scripts/import_dataset.sh`)
2. `docker run` with env vars
3. Four sample queries from README
4. One RCA question (14:00–14:45 UTC or auto_latest)

Upload video to the same Google Drive folder.

---

## 4. Transcripts

Export Cursor chats into `transcripts/` and push:

```bash
git add transcripts/
git commit -m "Add coding agent transcripts"
git push
```
