"""A committed database revision shared by every application worker."""
import json
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session
from models import PortalRevision, db

EXCLUDED = {'portal_revisions', 'messages', 'research_community_messages', 'research_community_members',
            'notifications', 'outgoing_emails', 'audit_events'}


def changed(obj):
    if obj.__table__.name in EXCLUDED:
        return False
    state = inspect(obj)
    if obj in db.session.deleted:
        return True
    if obj.__table__.name == 'user_settings':
        history = state.attrs.values_json.history
        if history.added:
            try:
                before, after = (json.loads(value or '{}') for value in (history.deleted[0] if history.deleted else '{}', history.added[0]))
                before.pop('chat_group_reads', None); after.pop('chat_group_reads', None)
                return before != after
            except (ValueError, TypeError, AttributeError):
                pass
    return not state.persistent or db.session.is_modified(obj, include_collections=False)


def install_live_revision():
    @event.listens_for(Session, 'before_flush')
    def remember(session, context, instances):
        if any(changed(obj) for obj in (*session.new, *session.dirty, *session.deleted)):
            session.info['portal_changed'] = True

    @event.listens_for(Session, 'do_orm_execute')
    def remember_bulk(state):
        if (state.is_update or state.is_delete or state.is_insert) and getattr(getattr(state.statement, 'table', None), 'name', '') not in EXCLUDED:
            state.session.info['portal_changed'] = True

    @event.listens_for(Session, 'before_commit')
    def advance(session):
        if session.in_nested_transaction():
            return
        pending = session.info.pop('portal_changed', False) or any(changed(obj) for obj in (*session.new, *session.dirty, *session.deleted))
        if not pending:
            return
        # Finish domain writes before locking the shared revision row. This
        # keeps its lock last, after council/lecturer/room locks as well.
        session.flush()
        if session.get_bind().dialect.name == 'postgresql':
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        statement = insert(PortalRevision).values(id=1, revision=1).on_conflict_do_update(
            index_elements=['id'], set_={'revision': PortalRevision.revision + 1})
        session.connection().execute(statement)

    @event.listens_for(Session, 'after_transaction_end')
    def clear(session, transaction):
        if transaction.parent is None:
            session.info.pop('portal_changed', None)


def current_revision():
    return db.session.scalar(select(PortalRevision.revision).where(PortalRevision.id == 1)) or 0
