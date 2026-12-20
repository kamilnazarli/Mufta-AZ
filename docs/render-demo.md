# Free demo on Render

A public demo at no monthly cost, for showing the site to people. **Not for real
customers:** use made-up names, cars and phone numbers only.

| Part | Service | Free limits that matter |
|---|---|---|
| Website + API | Render, one Docker service (`render.yaml`, top-level `Dockerfile`) | Sleeps after 15 minutes without visitors; the next visit waits about a minute. 512 MB memory |
| Database | Neon | 1 GB. Render's own free database is deleted after 30 days, so it is not used |
| Photos | Cloudflare R2 | 10 GB. May ask for a card |
| Help chat | OpenAI | Pay per question. Set a monthly spending limit: the chat's own daily limit restarts whenever Render restarts |

Email is off, so "forgot password" and confirmation emails are not sent. Render's
free plan blocks the mail ports Gmail uses, and other senders need a domain of
your own. Set a forgotten password with step 5's `set-password` command instead.

Nothing from your own computer's database is copied: the demo starts empty.

## Setup

The values you copy below are secrets. Paste them only into Render or your own
terminal, never into a chat, a file in this project or GitHub.

1. **Neon** (neon.tech): create a project in **Frankfurt**. Press **Connect**,
   turn **Connection pooling** off, and copy the address (`postgresql://...`).
2. **Cloudflare** (dash.cloudflare.com → R2): create a bucket named exactly
   `mufta-demo` and keep it private. Then create an R2 API token with
   **Object Read & Write** for that bucket only. Copy the Access Key ID, the
   Secret Access Key and the S3 endpoint (`https://....r2.cloudflarestorage.com`,
   without the bucket name at the end).
3. **Render** (render.com): sign up with GitHub. **New → Blueprint**, choose this
   repository, and fill in what it asks for:

   | Render asks for | Paste |
   |---|---|
   | `DATABASE_URL` | Neon address |
   | `S3_ENDPOINT_URL` | R2 endpoint |
   | `S3_ACCESS_KEY_ID` | R2 Access Key ID |
   | `S3_SECRET_ACCESS_KEY` | R2 Secret Access Key |
   | `OPENAI_API_KEY` | OpenAI key |

4. Wait until Render shows **Live**, then open the address it shows. The
   database tables are created on the first start.
5. Fill the demo from your own computer. Open a **new** PowerShell window in
   `backend`, and paste the Neon address when asked:

   ```powershell
   $env:DATABASE_URL = Read-Host "Neon address"
   uv run python -m app.modules.accounts.cli create-admin --email YOUR-EMAIL --full-name "Admin"
   uv run python -m app.modules.garages.cli seed-demo
   uv run python -m app.modules.knowledge.cli import-starter
   ```

   A forgotten password, in the same window:
   `uv run python -m app.modules.accounts.cli set-password --email ...`

   **Close that window afterwards.** Until then its commands change the online demo.

## Check after the first start

- Log in, upload a photo to a garage, and see it on the garage's page (R2).
- Ask the help chat a question (OpenAI).
- Visitor addresses: the login limit trusts Render's `CF-Connecting-IP` header.
  Send 21 wrong logins, each with a different made-up `CF-Connecting-IP`; the last
  must answer 429. If it does not, visitors can fake the header: delete
  `CLIENT_IP_HEADER` in `render.yaml`.

## Later versions

Render builds and publishes every change merged to `main`. Pages can be
unavailable while the service restarts.
