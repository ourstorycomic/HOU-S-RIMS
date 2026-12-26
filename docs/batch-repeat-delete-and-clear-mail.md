# Batch deletion and clearing the notification inbox

The reported DELETE `/api/batches/29` returned 404 after the batch had already been deleted. A read-only production check confirmed that no batches remained and the deletion audit recorded batch 29. The stale card was still available in the open page.

Deleting an absent batch now returns success with `already_deleted: true`. Authentication and staff authorization still apply, and a repeat does not create another deletion audit. The browser removes the card immediately after success, prevents duplicate submissions, and shows failures inside the confirmation so the user can retry. Existing periodic synchronization removes deleted cards from other open faculty pages. Authenticated HTML is no longer stored in the HTTP cache, and pages restored from browser history request fresh state.

The inbox header now offers **Xóa tất cả thư**. An inline confirmation explains that both read and unread notifications across all pages will be permanently removed. DELETE `/api/notifications` is scoped to the session user. It preserves chat messages, group memberships, pending invitation actions and other users' notifications. After success, the inbox list, detail pane, pagination, counters and notification cache are cleared. In-flight reads complete before deletion, and older sync/page responses cannot restore deleted rows.

Validation uses synthetic accounts and data with SMTP disabled:

- 7 batch-deletion integration cases, including dependent reports, rollback, repeated deletion and authorization.
- 12 mailbox/registration integration cases, including owner-only bulk deletion and retained invitation actions.
- 11 focused Chrome cases covering cancellation, inline errors, duplicate clicks, stale faculty pages, immediate card removal, mobile confirmation, all-page deletion and delayed responses.
- 106 existing Chrome workflow cases across student, lecturer and faculty screens.
- 272 system audit checks, 24 communication cases, 13 workflow-polish cases and 9 report-mail cases.

Production verification is read-only apart from login/logout sessions. No real batches or notifications are deleted during release checks.
