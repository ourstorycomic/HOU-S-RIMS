# Application email delivery

Actions commit email to `outgoing_emails` before requesting delivery. SMTP never runs in page polling or the request that creates a batch, invitation or report announcement.

Production uses the private Vercel Schedule `mail_delivery.deliver`, declared in `vercel.json` and `mail_jobs.py`. After committing new email, the app requests an immediate invocation using Vercel's deployment OIDC identity. Each run processes at most 10 messages and requests another run when eligible messages remain. A 15-minute schedule recovers missed handoffs and retryable failures. The handler is disabled outside Production and does not have a public URL or need a shared cron secret.

References: [Python scheduled handlers](https://vercel.com/docs/schedules/handle-runs#python-module-targets), [Schedules SDK](https://vercel.com/docs/schedules/sdk/python).

Set `MAIL_USERNAME` to the sending Gmail address and `MAIL_PASSWORD` to its Google app password in Production. Never use the Google sign-in password. The SDK and dependencies are pinned in `requirements.lock`.

This existing project opts into Vercel's large Python functions with the Production configuration variable `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`. Both Flask and the private scheduled handler must build successfully before delivery is available. QA files, documentation and sample reference documents are excluded from the Flask function bundle; runtime uploads and assets are preserved.

Newly queued emails carry `automatic_delivery: 1`. All automated workers restrict processing and lease recovery to that marker. The unmarked legacy backlog stays untouched, as requested by the owner on December 26, 2026. Do not backfill markers or drain that backlog without separate approval. Manual `drain_outbox()` remains an operator primitive and must not be run unscoped against Production.

For another deployment platform, run a persistent worker with SMTP and database settings:

```powershell
python scripts/run_mail_worker.py --interval 60 --limit 10
```

This worker also processes only new marked messages. The existing `/api/notifications/cron/deliver-mail` endpoint is an alternative for an external scheduler; it requires `CRON_SECRET` bearer authentication and excludes legacy mail.

Faculty/admin users can inspect new pending mail, held legacy mail, sent/failed totals and the last attempt through `/api/notifications/delivery-status`. A POST to that endpoint tests SMTP authentication without sending a message. Credentials and recipient addresses are never returned.

The worker preserves retry attempts when SMTP configuration is missing. Existing atomic claims and retry delays prevent concurrent workers from intentionally sending the same completed row again. SMTP itself cannot guarantee exactly-once delivery after an ambiguous network failure.
