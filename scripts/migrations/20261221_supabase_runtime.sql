-- Supabase runtime schema update, prepared 2026-12-21.

-- Review and back up the target public schema before execution.

-- Adds the ten tables required by the current app. No existing records are copied or removed.

-- New internal tables deny anonymous and Supabase authenticated Data API access.

BEGIN;

SET LOCAL lock_timeout = '5s';

SET LOCAL statement_timeout = '20s';

SET LOCAL search_path = public;

CREATE TABLE IF NOT EXISTS audit_events (
	id SERIAL NOT NULL,
	actor_id INTEGER,
	action VARCHAR(80) NOT NULL,
	entity_type VARCHAR(50) NOT NULL,
	entity_id VARCHAR(100) NOT NULL,
	details_json TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.audit_events FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.audit_events_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS outgoing_emails (
	id SERIAL NOT NULL,
	recipient VARCHAR(120) NOT NULL,
	subject VARCHAR(255) NOT NULL,
	payload_json TEXT NOT NULL,
	status VARCHAR(20) NOT NULL,
	attempts INTEGER NOT NULL,
	available_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_outgoing_emails_status ON outgoing_emails (status);

ALTER TABLE public.outgoing_emails ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.outgoing_emails FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.outgoing_emails_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS revoked_tokens (
	jti VARCHAR(64) NOT NULL,
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (jti)
);

CREATE INDEX IF NOT EXISTS ix_revoked_tokens_expires_at ON revoked_tokens (expires_at);

ALTER TABLE public.revoked_tokens ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.revoked_tokens FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS profile_evidence (
	id SERIAL NOT NULL,
	user_id INTEGER NOT NULL,
	kind VARCHAR(30) NOT NULL,
	item_id INTEGER,
	version INTEGER NOT NULL,
	is_current BOOLEAN NOT NULL,
	issuer VARCHAR(200) NOT NULL,
	reference_code VARCHAR(150),
	source_url VARCHAR(1000),
	claim_json TEXT NOT NULL,
	status VARCHAR(20) NOT NULL,
	review_requested BOOLEAN NOT NULL,
	scoring_eligible BOOLEAN NOT NULL,
	rule_reference VARCHAR(1000),
	submitted_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	reviewer_id INTEGER,
	reviewed_at TIMESTAMP WITHOUT TIME ZONE,
	review_method VARCHAR(30),
	review_reference VARCHAR(1000),
	review_note TEXT,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id),
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_profile_evidence_is_current ON profile_evidence (is_current);

CREATE INDEX IF NOT EXISTS ix_profile_evidence_review_requested ON profile_evidence (review_requested);

CREATE INDEX IF NOT EXISTS ix_profile_evidence_status ON profile_evidence (status);

CREATE INDEX IF NOT EXISTS ix_profile_evidence_user_id ON profile_evidence (user_id);

ALTER TABLE public.profile_evidence ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.profile_evidence FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.profile_evidence_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS progress_rounds (
	id SERIAL NOT NULL,
	batch_id INTEGER NOT NULL,
	name VARCHAR(100) NOT NULL,
	deadline TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	required BOOLEAN NOT NULL,
	description TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(batch_id) REFERENCES batches (id)
);

ALTER TABLE public.progress_rounds ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.progress_rounds FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.progress_rounds_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS user_settings (
	user_id INTEGER NOT NULL,
	values_json TEXT NOT NULL,
	PRIMARY KEY (user_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

ALTER TABLE public.user_settings ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.user_settings FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS evidence_files (
	id SERIAL NOT NULL,
	evidence_id INTEGER NOT NULL,
	storage_name VARCHAR(100) NOT NULL,
	original_name VARCHAR(255) NOT NULL,
	mime_type VARCHAR(80) NOT NULL,
	size_bytes INTEGER NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(evidence_id) REFERENCES profile_evidence (id) ON DELETE CASCADE,
	UNIQUE (storage_name)
);

CREATE INDEX IF NOT EXISTS ix_evidence_files_evidence_id ON evidence_files (evidence_id);

ALTER TABLE public.evidence_files ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.evidence_files FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.evidence_files_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS evidence_reviews (
	id SERIAL NOT NULL,
	evidence_id INTEGER NOT NULL,
	actor_id INTEGER NOT NULL,
	action VARCHAR(30) NOT NULL,
	method VARCHAR(30),
	reference VARCHAR(1000),
	reason TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(evidence_id) REFERENCES profile_evidence (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS ix_evidence_reviews_evidence_id ON evidence_reviews (evidence_id);

ALTER TABLE public.evidence_reviews ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.evidence_reviews FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.evidence_reviews_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS milestone_policies (
	milestone_id INTEGER NOT NULL,
	required BOOLEAN NOT NULL,
	PRIMARY KEY (milestone_id),
	FOREIGN KEY(milestone_id) REFERENCES milestones (id) ON DELETE CASCADE
);

ALTER TABLE public.milestone_policies ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.milestone_policies FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS round_milestones (
	id SERIAL NOT NULL,
	round_id INTEGER NOT NULL,
	topic_id INTEGER NOT NULL,
	milestone_id INTEGER NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_round_topic UNIQUE (round_id, topic_id),
	FOREIGN KEY(round_id) REFERENCES progress_rounds (id),
	FOREIGN KEY(topic_id) REFERENCES topics (id),
	UNIQUE (milestone_id),
	FOREIGN KEY(milestone_id) REFERENCES milestones (id)
);

ALTER TABLE public.round_milestones ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.round_milestones FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.round_milestones_id_seq FROM PUBLIC, anon, authenticated;

ALTER TABLE public.groups ALTER COLUMN status TYPE VARCHAR(30);

-- Keep the local portfolio and document fixes when applying the dev schema.
ALTER TABLE public.achievements ADD COLUMN IF NOT EXISTS achieved_on DATE;

ALTER TABLE public.profile_evidence ADD COLUMN IF NOT EXISTS source_urls TEXT;

ALTER TABLE public.batches ALTER COLUMN guidance_doc TYPE TEXT;

UPDATE public.users SET role = lower(role)
WHERE lower(role) IN ('student', 'lecturer', 'faculty', 'admin');

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_student_id
ON public.users ((nullif(lower(trim(student_id)), '')));

CREATE UNIQUE INDEX IF NOT EXISTS uq_group_student ON public.group_members (group_id, student_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_group_batch_topic ON public.topics (group_id, batch_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_council_member ON public.council_members (council_id, mentor_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_independent_grade ON public.evaluations (council_id, topic_id, evaluator_id);

COMMIT;
