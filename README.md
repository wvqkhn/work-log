# Work Log

A self-hosted, single-user work log for developers. Runs entirely on **Cloudflare Pages + D1** — no server, no framework, no build step.

Write what you did each day in Markdown-ish text, browse it on a timeline, attach screenshots, and optionally let a small Python scanner pull your own Git commits in automatically.

> 中文说明见 [README.zh-CN.md](README.zh-CN.md)

![Timeline, light theme](preview/timeline-light.png)

## Features

- **Password login** — one shared password, signed HttpOnly cookie (30 days). No user table, no email verification.
- **Timeline / card views** — group by day, newest first; switch at any time, the choice is remembered.
- **Markdown rendering** — headings, lists, and inline `code` are rendered (no external library).
- **Date range filter** — pick `from` / `to`, combined with keyword search or month filtering.
- **Image attachments** — up to 6 per entry, compressed in the browser to ≤ 800 KB before upload; click to open the original.
- **4 themes** — light, dark (Catppuccin Mocha), Nord, and a Solarized-Light "reading" theme. Follows the system setting by default.
- **Export** — dump the current filter result as a Markdown file, images included.
- **Git scanner (optional)** — discovers local repos, filters commits by author, collects today's uncommitted changes, and pushes a daily digest to the site. Can also backfill the past N months.

## Stack

| Layer | Choice | Notes |
|---|---|---|
| Hosting | Cloudflare Pages | static files + Functions |
| API | Pages Functions | `/functions/api/*.js` |
| Database | Cloudflare D1 (SQLite) | one table for entries, one for attachments |
| Frontend | single HTML file | vanilla JS, CSS variables, zero dependencies |
| Auth | shared password → SHA-256 cookie | see `functions/_middleware.js` |

Total footprint is a few hundred KB, and it costs nothing on the Cloudflare free tier.

## Quick start

```bash
git clone https://github.com/wvqkhn/work-log.git
cd work-log
npm i -g wrangler        # or use `npx wrangler`
wrangler login
```

### 1. Create the database

```bash
wrangler d1 create worklog
```

Copy the `database_id` it prints into `wrangler.toml`:

```toml
[[d1_databases]]
binding = "DB"
database_name = "worklog"
database_id = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
```

Create the schema (and optionally load sample rows):

```bash
wrangler d1 execute worklog --remote --file=./schema.sql
wrangler d1 execute worklog --remote --file=./seed.sql   # optional demo data
```

### 2. Set the secrets

```bash
# choose any password you like
wrangler pages secret put WORKLOG_PASSWORD --project-name worklog

# random string; changing it invalidates all existing sessions
wrangler pages secret put WORKLOG_SECRET --project-name worklog
```

### 3. Deploy

```bash
wrangler pages deploy public --project-name worklog --branch main
```

First deploy creates the project and gives you `https://<something>.worklog.pages.dev`. Open it, log in with the password from step 2.

### 4. Custom domain (optional)

The easiest path is Pages → your project → **Custom domains**. If your API token lacks `Zone.DNS:Edit`, Pages will stay stuck in `pending`; in that case use the reverse-proxy Worker in `gateway/` instead, because Workers custom domains create the DNS record automatically on deploy:

```bash
cd gateway
# edit wrangler.toml: routes pattern → your domain
# edit index.js:      ORIGIN       → https://<something>.worklog.pages.dev
wrangler deploy
```

## Local development

```bash
cp .dev.vars.example .dev.vars     # fill in the same password
wrangler pages dev public --d1 DB=<database_id>
```

## Git scanner (optional)

`scanner/` is a standalone Python 3 script with no dependencies. It reads config from `scanner/config.json` (gitignored), which you create from the example:

```bash
cd scanner
cp config.example.json config.json
# edit authors (your commit email / name), roots (folders to scan), sites (your site URL)

python3 scan_git.py --collect                  # discover repos → repos.json
python3 scan_git.py --since 2026-12-01         # today's commits + uncommitted files
./daily_push.sh                                # same, and push to the site
python3 scan_git.py --backfill --months 12     # backfill history, one entry per day
```

What it does:

- Walks `roots` for `.git` directories (skipping `node_modules`, `dist`, `.venv`, …)
- Keeps only commits whose author email or name contains one of your `authors` strings
- Includes commit short hash as the version marker; uncommitted files are listed only if their mtime falls on the scanned date
- Strips credentials from remote URLs before writing `repos.json`
- Writes one entry titled `Git 提交汇总` (`project = Git 提交`) per day; `--backfill` skips dates that already have one, so re-running is safe

Schedule it with cron if you want a daily digest:

```cron
30 22 * * * cd /path/to/work-log/scanner && ./daily_push.sh
```

## API

All routes except `/api/login` and `/api/logout` require the `wl` cookie.

| Method | Path | Body / Query |
|---|---|---|
| POST | `/api/login` | `{ "password": "..." }` |
| POST | `/api/logout` | — |
| GET | `/api/entries` | `?month=YYYY-MM` or `?from=&to=`, plus `&q=` |
| POST | `/api/entries` | `{ date, title, content, project, tags, images? }` |
| PUT | `/api/entries/{id}` | same as POST, plus `keep: [attachmentId]` |
| DELETE | `/api/entries/{id}` | — |
| GET | `/api/files/{id}` | returns the image binary |

`images` is an array of `{ name, mime, data }` where `data` is base64 without the `data:` prefix. Images live in D1, capped at 800 KB each — enough for screenshots; swap in R2 if you need full-resolution photos.

## Themes

Colors are CSS variables on `:root`; a theme is just another `html[data-theme="..."]` block in `public/index.html`. Adding one means copying a block and changing ~20 values.

## Screenshots

| Light | Dark |
|---|---|
| ![](preview/timeline-light.png) | ![](preview/timeline-dark.png) |

| Nord | Reading (Solarized) |
|---|---|
| ![](preview/timeline-nord.png) | ![](preview/timeline-sepia.png) |

Entry editor, and the mobile layout:

| Editor | Mobile |
|---|---|
| ![](preview/editor.png) | ![](preview/mobile-dark.png) |

## Notes & limits

- Single user by design: one password, one data set. Multi-user would need real accounts and per-row permissions.
- No offline mode or sync; it is a web page talking to D1.
- Images are stored base64 in D1. That is fine for dozens of screenshots, not for a photo library.
- The scanner runs on your machine — it reads local repos, nothing is uploaded except the digest text.

## Publishing your own fork

```bash
# on github.com: create an empty repo, e.g. work-log (no README, no .gitignore)
git remote add origin git@github.com:<you>/work-log.git
git push -u origin main
```

Then edit the two `README` files to point the clone URL at your repo, and update `gateway/index.js` + `gateway/wrangler.toml` if you use a custom domain.

Nothing in this repo contains real passwords, database ids, domains, or commit history: `wrangler.toml` ships a placeholder `database_id`, `.dev.vars` and `scanner/config.json` are gitignored, and `seed.sql` holds only fictional sample rows. Run `git grep -n "REPLACE_WITH_YOUR_D1_DATABASE_ID"` before your first push to see what still needs a real value.

## License

MIT
