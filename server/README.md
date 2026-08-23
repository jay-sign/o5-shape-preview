# o5 Shape — Cloudflare Credentials & Kill Switch Gateway

This server manages your active credentials and provides a global **Kill Switch** for all o5 Shape desktop client users.

---

## 1. Quick Deploy to Cloudflare (Free)

### Prerequisites
- Node.js installed
- Free Cloudflare account (https://dash.cloudflare.com)

### Steps to Deploy
```bash
# 1. Open the server directory
cd server

# 2. Install dependencies (Wrangler)
npm install

# 3. Log in to Cloudflare (only needed once)
npx wrangler login

# 4. Sync credentials & deploy!
npm run deploy
```

Once deployed, Cloudflare gives you a URL like:
`https://o5-shape-gateway.<your-subdomain>.workers.dev`

---

## 2. How to Use the Kill Switch

To immediately disable generation for all users worldwide:

### Method A: From Cloudflare Dashboard (Instant)
1. Go to **Cloudflare Dashboard** → **Workers & Pages** → **`o5-shape-gateway`**
2. Go to **Settings** → **Variables and Secrets**
3. Change `SERVICE_ENABLED` to `"false"`
4. Click **Save and Deploy**
5. **Result**: Every user is blocked immediately with: *"o5 Shape generation service is currently offline for maintenance."*

### Method B: From `wrangler.toml`
1. Edit `server/wrangler.toml`:
   ```toml
   [vars]
   SERVICE_ENABLED = "false"
   ```
2. Run `npm run deploy`.

---

## 3. How to Add / Replace Google Accounts

1. Put new `.json` credential files into `server/credentials/antigravity/` (or `gemini-cli/` / `codex/`).
2. Run:
   ```bash
   npm run deploy
   ```
3. All desktop clients will automatically receive the new account pool on startup without an app rebuild!
