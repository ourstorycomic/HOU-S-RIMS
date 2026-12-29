"""Run isolated suites sequentially and fail the command on any failed check."""
from pathlib import Path
import json,subprocess,sys,os
ROOT=Path(__file__).resolve().parents[1]
SUITES=[('audit_system.py','audit-results.json'),('audit_extended.py','audit-extended-results.json'),('audit_workflow.py','audit-workflow-results.json'),('regression_fixes.py','fix-regression-results.json'),('check_communications.py','communications-results.json'),('check_profile_evidence.py','profile-evidence-results.json')]
SUITES.append(('check_validation.py','validation-results.json'))
SUITES.append(('check_flow_paths.py','flow-path-results.json'))
SUITES += [(script,None) for script in ('check_submission_rounds.py','check_council_reports.py',
    'check_faculty_report_reviews.py','check_report_deletion.py','check_report_issuance.py','check_report_mail.py')]
SUITES.append(('check_workflow_polish.py',None))
SUITES.append(('check_batch_deletion.py',None))
SUITES.append(('check_mailbox_registration.py',None))
SUITES.append(('check_invitation_history.py',None))
SUITES += [(script,None) for script in ('check_invitation_banners_approval.py','check_live_chat_mentor_mail.py')]
SUITES.append(('check_automatic_mail.py',None))
SUITES.append(('check_faculty_scope.py',None))
SUITES.append(('check_reported_issues.py',None))
SUITES.append(('check_profile_calendar_alignment.py',None))
SUITES.append(('check_calendar_workspace.py',None))
SUITES.append(('check_directory_council.py',None))
SUITES.append(('check_batch_guidance.py',None))
SUITES.append(('check_majors.py',None))
SUITES.append(('check_research_alignment.py',None))
SUITES.append(('check_workspace_polish.py',None))
SUITES.append(('check_report_direct_uploads.py',None))
SUITES.append(('check_reporting_stages.py',None))
SUITES.append(('check_additional_report_types.py',None))
SUITES.append(('check_dynamic_submission_tabs.py',None))
SUITES.append(('check_council_grading_dates.py',None))
SUITES.append(('check_council_workspace_integrity.py',None))
SUITES.append(('check_faculty_topics_profiles.py',None))
SUITES.append(('check_research_community.py',None))
SUITES.append(('check_chat_members.py',None))
SUITES.append(('check_email_download_login.py',None))
SUITES.append(('check_mentor_live_updates.py',None))
SUITES.append(('check_council_room_rename.py',None))

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--start-at',choices=[script for script,_ in SUITES])
    options=parser.parse_args()
    rows=[]
    start=next((i for i,(script,_) in enumerate(SUITES) if script==options.start_at),0)
    if start:
        prior=json.loads((ROOT/'qa'/'fix-summary.json').read_text(encoding='utf-8'))['suites']
        for (script,_),row in zip(SUITES[:start],prior):
            if row['suite']!=script or row['exit_code'] or row['summary'].get('FAIL') or not row['summary'].get('PASS'):
                raise RuntimeError('Cannot resume without successful prior evidence: '+script)
            rows.append(row)
        if len(rows)!=start:raise RuntimeError('Missing prior suite evidence')
    for script,result in SUITES[start:]:
        log=ROOT/'qa'/('final-'+script.removesuffix('.py')+'.log')
        with log.open('w',encoding='utf-8') as stream:
            environment=os.environ.copy()
            environment.setdefault('HOU_QA_DATABASE_NAME','runner-'+script.removesuffix('.py')+'.sqlite.db')
            process=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'qa'/script)],cwd=ROOT,env=environment,stdout=stream,stderr=subprocess.STDOUT)
        data={};issues=[]
        if not process.returncode:
            if result:
                data=json.loads((ROOT/'qa'/result).read_text(encoding='utf-8'))
            else:
                # Report suites print a bounded JSON result and fail their exit
                # code on any failed case, without creating a tracked artifact.
                for line in reversed(log.read_text(encoding='utf-8').splitlines()):
                    try:
                        output=json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(output,dict) and isinstance(output.get('checks'),int) and isinstance(output.get('failures'),list):
                        failed=len(output['failures'])
                        data={'summary':{'PASS':output['checks']-failed,'FAIL':failed}}
                        break
                if not data:issues.append('Missing report-suite result summary')
        summary=data.get('summary',{})
        if data.get('route_collisions'):issues+=data['route_collisions']
        for page in data.get('rendered_pages',[]):
            if page['script_errors'] or page['duplicate_ids'] or page['missing_assets']:issues.append(page)
        issues += [item for item in data.get('static_js',[]) if not item['ok']]
        row=dict(suite=script,exit_code=process.returncode,summary=summary,render_or_route_issues=len(issues),result=result)
        rows.append(row);print(json.dumps(row),flush=True)
        if process.returncode or summary.get('FAIL') or issues:
            # Surface the failed assertion in Actions without printing request payloads.
            failures=[item for item in data.get('cases',[]) if item.get('status')=='FAIL']
            if os.getenv('GITHUB_ACTIONS')=='true':
                # A public check annotation lets maintainers see the failed assertion
                # without downloading the full artifact or opening thousands of log lines.
                reasons=[str(item.get('error') or item.get('name') or 'Assertion failed') for item in failures[:2]]
                detail=' | '.join(reasons or [str(item) for item in issues[:2]])
                if not detail:detail=log.read_text(encoding='utf-8')[-1500:]
                detail=detail[-2000:].replace('%','%25').replace('\r','%0D').replace('\n','%0A')
                print(f'::error title=Isolated checks - {script}::{detail}',flush=True)
            for failure in failures[:10]:
                detail=failure.get('error') or failure.get('trace') or 'Assertion failed'
                print(json.dumps({'suite':script,'failed_check':failure.get('name'),'detail':str(detail)[-2000:]},ensure_ascii=False),flush=True)
            if process.returncode or not failures:
                print(log.read_text(encoding='utf-8')[-8000:],flush=True)
            (ROOT/'qa'/'fix-summary.json').write_text(json.dumps(dict(total_checks=sum(sum(r['summary'].values()) for r in rows),passed=sum(r['summary'].get('PASS',0) for r in rows),failed=max(1,sum(r['summary'].get('FAIL',0) for r in rows)),suites=rows),indent=2),encoding='utf-8')
            print('Failed; see '+str(log),flush=True)
            return 1
    total=sum(row['summary'].get('PASS',0) for row in rows)
    result=dict(total_checks=total,passed=total,failed=0,suites=rows)
    (ROOT/'qa'/'fix-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('All '+str(total)+' isolated checks passed.',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
