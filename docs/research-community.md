The shared **NCKH chung** conversation is available in the student and lecturer chat workspaces and in the Faculty **Tin nhắn** page at `/faculty/chat`.

Faculty/admin accounts and the mentor, leader and accepted/joined students of any officially approved topic can participate. Approval enrolls participants in the same transaction; repeated approval is idempotent. Membership also covers approved topics from completed research batches. Every API request and attachment download checks current eligibility, so a stored membership record cannot retain access after all approved affiliations are removed.

Shared messages and per-user read positions use `research_community_messages` and `research_community_members`. Existing project and private conversations are unchanged. Text, files, media, search and unread badges use the existing chat UI and upload validation. Only opening unfiltered messages advances the reader's own cursor.

Before deploying, run `python scripts/migrate_research_community.py` against the intended database to preview, then add `--apply`. This creates only the two community tables, enables PostgreSQL RLS for backend-only access, and enrolls existing eligible users without changing their account, project or chat records. Re-running preserves read positions and message history.

Validation: `qa/check_research_community.py`, the integrated `qa/run_checks.py`, and `qa/run_research_community_browser.py` (owned Chrome/local synthetic server; no real email or production messages).

The conversation information sidebar also lists current participants for shared, project and private chats. It shows names, roles and avatars, supports Vietnamese name searches without accents, and opens each person's existing public profile in a new tab so chat drafts remain intact. Participant endpoints use the same room authorization as messages and exclude pending/declined group invitations. Community lists use current eligibility, including revocation. Late responses from previously selected conversations are discarded. No database migration is required for this sidebar addition.

Participant checks: `qa/check_chat_members.py` and `qa/run_chat_members_browser.py`, including actual profile clicks, phone layout, large-list scrolling, request retry and conversation-switch races.
