# CDM on a server

`deploy/docker-compose.server.yml` adds four things to `docker-compose.yml`:

- **HTTPS** through Caddy, which gets and renews the certificate itself (Let's Encrypt).
- **The staff pages** at the same address: `https://cdm.example.ae/workflows`, `/answers` and the rest. Caddy sends
  `/v1` and `/docs` to CDM and every other address to the pages, which call CDM at the address they came from.
- **CDM itself closed to the outside.** Port 8000 is not published; only Caddy reaches it, over Docker's internal network.
  Caddy also adds security headers: HSTS, nosniff, no framing and no referrer.
- **A backup every day**, kept in its own volume. The newest 30 are kept (`CDM_BACKUP_KEEP`). The first backup is taken a
  minute after start, then one every 24 hours. Only files the backup made (`cdm-backup-*.zip`) are ever removed, and only
  after a new backup succeeded.

## What you need

- A Linux server with Docker, at least 4 CPUs and 8 GB of memory. CDM uses about 1.1 GB with its text encoder.
- **For UAE government data, a server in the UAE.**
- A name, such as `cdm.example.ae`, pointing at the server, with ports 80 and 443 open.

## Start

Make a file named `.env` next to `docker-compose.yml`, readable only by you. Do not commit it.

```bash
CDM_DOMAIN=cdm.example.ae
CDM_HMAC_SECRET=<64 random hex characters: python -c "import secrets; print(secrets.token_hex(32))">
CDM_SECRETS_KEY=<32 random bytes in base64: python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())">
CDM_BOOTSTRAP_API_KEY_HASH=<sha256 of your first key: python -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" cdm_your_key>
CDM_BOOTSTRAP_TENANT_ID=your_organization
CDM_LLM_PROVIDER=none
```

The staff pages come from the same address as CDM, so they need no `CDM_CORS_ORIGINS`. Set it only for pages served
from another address: it lists the web addresses whose pages may call CDM from a browser; in production none may until
it is set.

Then:

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.server.yml up -d --build
curl https://cdm.example.ae/v1/ready
```

Keep `CDM_HMAC_SECRET` and `CDM_SECRETS_KEY` somewhere apart from the backups. Without them, the audit trail cannot be
verified and tenants' LLM keys cannot be read.

## Where messages go

Each message is read by an LLM. Choose where it runs before real cases arrive:

| Setting | Where messages go |
|---|---|
| `CDM_LLM_PROVIDER=none`, and the tenant adds its own model (`PUT /v1/tenant/llm`, an OpenAI-compatible address) | To that model only. **To keep data in the UAE, use a model hosted in the UAE**, or one running inside your own network. |
| `CDM_LLM_PROVIDER=none`, and no tenant model | Nowhere. The rules still run, but facts are not read from the message, so most cases go to a person. |
| `CDM_LLM_PROVIDER=anthropic` or `groq`, with `CDM_LLM_COGNITION=1` | To that outside service, which may be outside the UAE. |

`GET /v1/tenant/llm` says where a tenant's messages go, and the playground shows it on the Workflows page.

## Backups

```bash
docker exec cdm-server-backup cat /backups/backup-log.txt                     # one line per backup
docker cp cdm-server-backup:/backups ./cdm-backups                           # copy them off the server
```

**Copy the backups to another place every day**, such as another server or encrypted storage: a backup on the same disk
is lost with that disk. The zips are not encrypted and hold customers' messages, so keep the copy private.

To restore, stop CDM, restore into a new, empty folder, and start CDM on it:

```bash
python scripts/backup.py restore cdm-backup-YYYY-MM-DD_HHMMSS.zip --to restored-data
```

## Request limits

Each API key allows 120 requests a minute by default (`rate_limit_rpm`). Beyond that, CDM answers 429 until the minute
passes. Raise it per key for an organization with many staff.

## Measured

On 2026-12-22 the setup was started on a Windows laptop (Docker Desktop, 7.4 GB), with `CDM_DOMAIN=localhost`, other
ports and no LLM, and each case was sent through HTTPS:

| Users at once, for 40 seconds | Cases saved | Failed | Cases a second | Median time | 95% under |
|---|---|---|---|---|---|
| 5 | 448 | 0 | 11.2 | 0.25 s | 1.33 s |
| 20 | 549 | 0 | 13.7 | 1.35 s | 2.30 s |

With an LLM reading each message, add the LLM's own time, usually 1 to 3 seconds a case, and its own limits. The first
daily backup was taken and restored, with all 7 files checked. Plain HTTP was redirected to HTTPS. Port 8000 was not
published.

The staff pages were served through the same HTTPS address on 2026-12-22: the Workflows and Service answers pages
loaded, every call went to that address, and none failed. Their container uses about 230 MB.
