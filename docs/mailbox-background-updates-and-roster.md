# Keep the mailbox open during background updates

The shared quick-notification helper previously used SweetAlert's single active popup. A background chat update could therefore replace the mailbox dialog. Quick notifications now use the existing Bootstrap toast region. The invitation success notification uses the same helper. Toast text is inserted as text, and updates do not move focus or replace the selected message, sidebar rows or scroll position.

The delete-all confirmation is now a native modal dialog above the mailbox. It does not participate in the mailbox layout. Cancel and Escape return to the same mailbox; confirmation retains the existing owner-scoped deletion and delayed-response protection. Empty-state text is centered in both panes, overriding the legacy rule that forced every list item to align left.

Faculty columns have been removed from registration and group-member tables, including server markup, client rerenders, the regular member view and the standalone group dialog. Live roster updates identify the status cell through a data attribute so removing a column cannot overwrite the remove-member action. The registration table retains four columns: member, student code, status and action.

Validation uses synthetic accounts, a local SQLite database and disabled SMTP:

- Real incoming private chat and published report notifications while the mailbox remains open.
- Stable popup identity, selected row, detail content, focus and scroll before and after new messages and toast expiry.
- Toast escaping, warning/error variants, existing confirmation dialogs, floating delete confirmation, Escape and mobile bounds.
- Four-column server markup and client rerenders; a real invitation rejection changes only the status cell and preserves the remove action.
- Centered empty states, deletion cancellation, request failures, duplicate clicks and delayed responses.

Production release checks do not send messages, publish reports or delete user data.
