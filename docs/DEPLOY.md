# Deploying a public demo (GitHub → Render, optionally Netlify)

**Never host this app publicly without demo mode.** The full app runs arbitrary code and its API has no authentication.
Set `SECUREAI_PUBLIC_DEMO=true` (the Dockerfile and `render.yaml` already do). In demo mode:

| Works | Disabled (HTTP 403) |
|---|---|
| lexer / parser / AST / semantic / symbol table / IR, optimiser preview, security scanner, PDF reports, themes | running or compiling code, saving/deleting projects, settings changes, AI assistant, stored history |

Scans are not stored, server file paths are hidden, and the UI shows a "Public demo" banner.

## 1. GitHub
Create an empty repository (no README/licence/.gitignore), then in the project folder:
```
git init
git add .
git status          # check: no node_modules, .venv, .env, backend/data
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```

## 2. Render (free web service, Docker)
New → Web Service → connect the repo → Language: Docker → Instance type: Free → add env var `SECUREAI_PUBLIC_DEMO=true` → Create.
Or New → Blueprint and select the repo (uses `render.yaml`). Health check path: `/api/health`. Every `git push` redeploys.

Free-tier facts (checked against Render's docs): the service sleeps after 15 minutes without traffic and takes about a minute to wake;
the file system is ephemeral (nothing is persisted, which is fine for demo mode).

## 3. Netlify (optional)
Netlify hosts static files only, so it needs the backend elsewhere. After Render works, put your Render URL into `netlify.toml`
(`to = "https://<service>.onrender.com/api/:splat"`), push, then Netlify → Add new site → Import from Git. `netlify.toml` sets the
build (`base=frontend`, `npm run build`, `dist`). Proxy requests time out after 26 s, so the first request after Render sleeps may fail; retry.
