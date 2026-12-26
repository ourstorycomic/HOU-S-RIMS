# Live updates and mentor selection

Desktop chat keeps the conversation list beside the message panel. Below 992px, selecting a conversation opens a separate screen with a back button. The active conversation survives resizing between these layouts.

Notification polling runs every three seconds while the page is visible, requests fresh responses and resynchronizes on focus, network recovery and tab navigation. Invitation banners update before registration panels, with revision guards preventing an older response from restoring a resolved invitation. Accepted members and group summaries update without a page reload or overwriting an unsaved title.

Approval progress uses the measured centers of the stage circles. Completed-stage percentage remains independent of the rail endpoint. Pending mentor review reaches stage two; faculty review reaches stage three. A ResizeObserver realigns the rail when the page or viewport changes.

Reselecting a rejected application's existing mentor no longer checks a replacement-only suggestion list that excludes that mentor. Role, quota, roster and official-decision checks remain in force. Other mentor choices still require the existing expertise check.

The faculty reassignment picker retains its default specialty filter, offers accent-insensitive search by name/department/research interests and paginates ten suggestions at a time. Matching candidates remain first when showing all mentors.

Validation on synthetic local data:

- 106 full browser cases, including all main role pages, report submission/review, chat rendering, calendars and phone/tablet layouts.
- 10 additional browser cases exercising automatic updates without manually invoking refresh/sync, both chat layouts, stage alignment at four widths and mentor search/pagination.
- 275 system checks and 60 lifecycle paths / 203 API operations.
- 6 mentor/mail-worker checks, 9 mail-format/delivery checks using mocked SMTP, and 13 workflow/performance checks.

Email delivery remains dependent on deployment SMTP credentials and an active mail worker/scheduler. Queue inspection found 435 pending production messages with zero delivery attempts. The change adds a protected worker endpoint, a standalone worker and a staff-only delivery-status dialog. It does not enable a scheduler, drain the production backlog or send a real email during validation. See `mail-delivery-setup.md` for configuration.
