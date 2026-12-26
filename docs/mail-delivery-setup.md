# Application email delivery

Application actions queue email in `outgoing_emails`; this is separate from in-app notifications. A queued record is not proof of SMTP delivery. The frontend never sends email while polling notifications.

Set `MAIL_USERNAME` to the sending Gmail address and `MAIL_PASSWORD` to its Google app password in the deployment's production environment. Do not use the Google account sign-in password. Configure the same values and production database access on a persistent worker, then run:

```powershell
python scripts/run_mail_worker.py --interval 60 --limit 10
```

Alternatively, set a random `CRON_SECRET` in Vercel and configure an external scheduler to call `GET /api/notifications/cron/deliver-mail` with `Authorization: Bearer <CRON_SECRET>` at the chosen interval. Keep that secret in the scheduler's secret store. The endpoint rejects missing/wrong credentials and processes at most 10 records per invocation. Repeated invocations deliver the remaining queue with the existing retry and claim rules. No scheduler is enabled automatically by this change.

The worker preserves retry attempts when SMTP configuration is missing. Faculty/admin users can inspect queue totals, configuration presence and the last delivery attempt through `/api/notifications/delivery-status` or the email-status button on the batch page. Credentials and recipient addresses are never returned by this status API.

Before starting delivery against a backlog, review whether old queued notifications are still relevant. The December 26 inspection found 435 pending emails with zero attempts; this change does not flush or delete them.
