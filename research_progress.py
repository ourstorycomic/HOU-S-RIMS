"""Report phases follow the campaigns actually opened for each topic."""
from business_rules import now_local
from models import db,Submission,RoundSubmission
from submission_rounds import completed


def reporting_state(topic):
    now=now_local()
    targets=[target for target in topic.report_round_targets
        if target.round.lifecycle_status in ('published','archived') and target.round.publication_at
        and target.round.publication_at<=now and target.round.opens_at<=now]
    round_ids=[target.round_id for target in targets]
    latest={}
    if round_ids:
        for link,submission in db.session.query(RoundSubmission,Submission).join(Submission,RoundSubmission.submission_id==Submission.id).filter(
                RoundSubmission.topic_id==topic.id,RoundSubmission.round_id.in_(round_ids)).order_by(RoundSubmission.version.desc()).all():
            latest.setdefault(link.round_id,submission)
    result={}
    for kind in ('outline','progress','final','slide'):
        rounds=[target.round for target in targets if target.round.report_type==kind]
        submissions=[latest.get(round.id) for round in rounds]
        done=sum(completed(submission) for submission in submissions)
        result[kind]=dict(opened=bool(rounds),total=len(rounds),done=done,
            status='approved' if rounds and done==len(rounds) else 'submitted' if any(submissions) else 'none')
    stage=1
    if result['outline']['opened']:stage=2
    if result['progress']['opened']:stage=3
    if result['final']['opened'] or result['slide']['opened']:stage=4
    if stage==4 and (topic.council_id or topic.defense_status in ('passed','failed')):stage=5
    result['stage']=stage
    return result
