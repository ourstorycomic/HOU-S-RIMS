# Confirmed members and invitation history

Only the leader and students who accepted an invitation count toward the displayed group size. Pending and declined recipients appear in a separate, collapsible invitation history. Declined entries show their response reason and offer re-invitation while the roster is editable. Acceptance moves the recipient into the confirmed roster and increments the count once.

The MSSV input and directory invitation button now share the same persisted invitation flow. They no longer stage lookup results as if they were members. The registration form, submitted-topic view, directory buttons and group dialogs use the same status distinction. Synchronization replaces the invitation state after a response, preserves existing topic metadata and ignores stale responses during an invitation request.

Invitation transitions are recorded in the existing audit table. Declined GroupMember rows remain available when a registration is submitted or the leader continues with confirmed members. Re-invitation reuses the same membership row and creates a new invitation message; a later response does not overwrite the response recorded on an older invitation message. This change needs no database schema migration.

The existing maximum of five occupied or reserved places remains enforced by the API. Pending invitations reserve places but do not count as confirmed members. Authorization, duplicate-pending checks and official-roster locks remain enforced.

Validation uses synthetic data and blocked SMTP. Targeted API cases cover decline, reload, re-invitation, acceptance, history retention during registration, capacity, authorization and preservation of earlier chat responses. Chrome cases exercise both invitation entry points, registered-topic history, confirmed counts and phone layout. Existing workflow and browser suites are rerun before release. Production checks do not send invitations or modify memberships.
