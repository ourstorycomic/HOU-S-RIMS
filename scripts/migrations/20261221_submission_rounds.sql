-- Submission-round feature schema. Apply only after reviewing and backing up the target database.

-- Prerequisite: existing application tables, including progress_rounds, must already exist.

-- Does not alter or remove existing reports. Legacy data is linked by the application migration.

BEGIN;

SET LOCAL lock_timeout = '5s';

SET LOCAL statement_timeout = '20s';

SET LOCAL search_path = public;

CREATE TABLE IF NOT EXISTS submission_rounds (
	id SERIAL NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	batch_id INTEGER NOT NULL, 
	report_type VARCHAR(20) NOT NULL, 
	faculty VARCHAR(150), 
	created_by_id INTEGER, 
	description TEXT NOT NULL, 
	content_requirements TEXT NOT NULL, 
	contact VARCHAR(300) NOT NULL, 
	opens_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	deadline TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	review_deadline TIMESTAMP WITHOUT TIME ZONE, 
	publication_at TIMESTAMP WITHOUT TIME ZONE, 
	status VARCHAR(20) NOT NULL, 
	review_flow VARCHAR(30) NOT NULL, 
	required BOOLEAN NOT NULL, 
	allow_late BOOLEAN NOT NULL, 
	allow_resubmission BOOLEAN NOT NULL, 
	submitter_role VARCHAR(20) NOT NULL, 
	file_requirements_json TEXT NOT NULL, 
	reminder_days_json TEXT NOT NULL, 
	revision INTEGER NOT NULL, 
	legacy_progress_round_id INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batches (id), 
	FOREIGN KEY(created_by_id) REFERENCES users (id), 
	UNIQUE (legacy_progress_round_id), 
	FOREIGN KEY(legacy_progress_round_id) REFERENCES progress_rounds (id)
);

CREATE INDEX IF NOT EXISTS ix_submission_rounds_batch_id ON submission_rounds (batch_id);

CREATE INDEX IF NOT EXISTS ix_submission_rounds_status ON submission_rounds (status);

ALTER TABLE public.submission_rounds ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.submission_rounds FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.submission_rounds_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS submission_round_documents (
	id SERIAL NOT NULL, 
	round_id INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	original_name VARCHAR(255) NOT NULL, 
	storage_name VARCHAR(100) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(round_id) REFERENCES submission_rounds (id) ON DELETE CASCADE, 
	UNIQUE (storage_name)
);

CREATE INDEX IF NOT EXISTS ix_submission_round_documents_round_id ON submission_round_documents (round_id);

ALTER TABLE public.submission_round_documents ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.submission_round_documents FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.submission_round_documents_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS submission_round_notices (
	id SERIAL NOT NULL, 
	round_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	event_key VARCHAR(120) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_round_notice_recipient UNIQUE (round_id, user_id, event_key), 
	FOREIGN KEY(round_id) REFERENCES submission_rounds (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

ALTER TABLE public.submission_round_notices ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.submission_round_notices FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.submission_round_notices_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS submission_round_targets (
	id SERIAL NOT NULL, 
	round_id INTEGER NOT NULL, 
	topic_id INTEGER NOT NULL, 
	milestone_id INTEGER, 
	extension_deadline TIMESTAMP WITHOUT TIME ZONE, 
	extension_reason TEXT, 
	revision_deadline TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_submission_round_topic UNIQUE (round_id, topic_id), 
	FOREIGN KEY(round_id) REFERENCES submission_rounds (id) ON DELETE CASCADE, 
	FOREIGN KEY(topic_id) REFERENCES topics (id) ON DELETE CASCADE, 
	FOREIGN KEY(milestone_id) REFERENCES milestones (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_submission_round_targets_round_id ON submission_round_targets (round_id);

CREATE INDEX IF NOT EXISTS ix_submission_round_targets_topic_id ON submission_round_targets (topic_id);

ALTER TABLE public.submission_round_targets ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.submission_round_targets FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.submission_round_targets_id_seq FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS round_submissions (
	submission_id INTEGER NOT NULL, 
	round_id INTEGER NOT NULL, 
	topic_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	is_late BOOLEAN NOT NULL, 
	configuration_revision INTEGER NOT NULL, 
	requirements_snapshot_json TEXT NOT NULL, 
	PRIMARY KEY (submission_id), 
	CONSTRAINT uq_round_submission_version UNIQUE (round_id, topic_id, version), 
	FOREIGN KEY(submission_id) REFERENCES submissions (id) ON DELETE CASCADE, 
	FOREIGN KEY(round_id) REFERENCES submission_rounds (id), 
	FOREIGN KEY(topic_id) REFERENCES topics (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_round_submissions_round_id ON round_submissions (round_id);

ALTER TABLE public.round_submissions ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.round_submissions FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS submission_files (
	id SERIAL NOT NULL, 
	submission_id INTEGER NOT NULL, 
	requirement_key VARCHAR(40) NOT NULL, 
	label VARCHAR(150) NOT NULL, 
	original_name VARCHAR(255) NOT NULL, 
	storage_name VARCHAR(100) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(submission_id) REFERENCES submissions (id) ON DELETE CASCADE, 
	UNIQUE (storage_name)
);

CREATE INDEX IF NOT EXISTS ix_submission_files_submission_id ON submission_files (submission_id);

ALTER TABLE public.submission_files ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.submission_files FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SEQUENCE public.submission_files_id_seq FROM PUBLIC, anon, authenticated;

COMMIT;
