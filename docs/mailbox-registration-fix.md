# Registration batch isolation and notification inbox

Registration now uses only the current active research batch. Removing the batch hides the form and disables submission, including in an already open student page after synchronization. A future or expired batch displays its registration message instead of an editable form. Existing topics remain visible within their own current batch.

The old cross-batch topic fallback was removed. Drafts are scoped to both student and batch; unscoped legacy drafts are discarded. Member acceptance is loaded from the current server group, never restored from local storage. A batch change or removed group clears the previous roster, mentor and draft. Opening a replacement batch starts a new registration.

The notification workbench opens in All. Its compact ID/read-state snapshot freezes the sidebar ordering and page membership for that open session. Reading a notice updates its label and counters in place. A subsequent opening takes a new snapshot, with unread notices first. The API rechecks ownership and fetches full content only for the requested page.

Legacy group-member actions are translated into safe structured links and render in the right detail pane. The text-based global click interceptor was removed so words in a notification summary cannot open a separate group popup. Mobile navigation preserves the sidebar scroll position when returning from a detail.

Validation on synthetic data, with SMTP disabled:

- 10 mailbox/registration API and rendering cases, including ownership, malformed requests, frozen pagination, batch deletion, future/expired batches and old-group isolation.
- 9 focused Chrome cases for default filtering, stable row identity and scrolling, inline group details, mobile navigation, deleted batches and replacement-batch drafts.
- 106 existing Chrome workflow cases across student, lecturer and faculty pages.
- 272 system audit checks, 60 workflow paths, 24 communication cases, 19 submission-round cases, 13 workflow-polish cases, 11 integrated workflow cases, 9 report-mail cases and 6 batch-deletion cases.

No production research batches or student records were deleted by these checks.
