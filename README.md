# Crypto News Scraper API (FastAPI)

Python FastAPI service that scrapes crypto news websites and returns normalized JSON.

## Target Sites
- https://www.theblock.co/
- https://cointelegraph.com/

## Windows Beginner Tutorial (copy/paste)

This guide is for users with no programming background.

### Step 1. Install `mise`
1. Open **Start** and search for **PowerShell**.
2. Open PowerShell and paste this command:

```powershell
winget install jdx.mise
```

If `winget` is not found, install **App Installer** from Microsoft Store, then run the command again.

### Step 2. Open the project folder in PowerShell
1. Open File Explorer and go to your project folder (the folder that contains `README.md`).
2. Click the address bar, type `powershell`, and press Enter.

### Step 3. First-time setup (copy all lines below)
Paste everything below and press Enter:

```powershell
mise trust
mise install
uv sync
mise run browsers
```

Wait until downloads finish. The browser download can take a few minutes.

### Step 4. Start the API
Paste:

```powershell
mise run run
```

When it starts, open this URL in your browser:
- `http://localhost:8000/docs`

You can test endpoints directly in the Swagger page.

If port `8000` is already in use, run:

```powershell
$env:PORT=8001; mise run run
```

Then open:
- `http://localhost:8001/docs`

## Linux/macOS Setup (mise + uv)
```bash
mise trust
mise install
uv sync
mise run browsers
mise run run
```

## Available mise Tasks
```bash
mise run setup
mise run browsers
mise run dev
mise run run
```

## Endpoints
- `GET /health`
- `GET /news?site=all&limit=10`
- `GET /news?site=all&limit=5&include_article=true`
- `GET /news?site=theblock&limit=10`
- `GET /news?site=cointelegraph&limit=10`
- `GET /news/article?url=https://cointelegraph.com/news/...`

Each item in `GET /news` includes:
- `article_endpoint`: internal link ready to scrape full post content.

## Examples
```bash
curl "http://localhost:8000/news?site=all&limit=5"
```

```bash
curl "http://localhost:8000/news/article?url=https://cointelegraph.com/news/bitcoin-price-hits-new-high"
```
