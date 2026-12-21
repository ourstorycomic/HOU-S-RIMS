"""Run isolated suites sequentially and fail the command on any failed check."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
SUITES=[('audit_system.py','audit-results.json'),('audit_extended.py','audit-extended-results.json'),('audit_workflow.py','audit-workflow-results.json'),('regression_fixes.py','fix-regression-results.json'),('check_communications.py','communications-results.json'),('check_profile_evidence.py','profile-evidence-results.json')]
SUITES.append(('check_validation.py','validation-results.json'))
SUITES.append(('check_flow_paths.py','flow-path-results.json'))

def main():
    rows=[]
    for script,result in SUITES:
        log=ROOT/'qa'/('final-'+script.removesuffix('.py')+'.log')
        with log.open('w',encoding='utf-8') as stream:
            process=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'qa'/script)],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        data=json.loads((ROOT/'qa'/result).read_text(encoding='utf-8')) if not process.returncode else {}
        summary=data.get('summary',{});issues=[]
        if data.get('route_collisions'):issues+=data['route_collisions']
        for page in data.get('rendered_pages',[]):
            if page['script_errors'] or page['duplicate_ids'] or page['missing_assets']:issues.append(page)
        issues += [item for item in data.get('static_js',[]) if not item['ok']]
        row=dict(suite=script,exit_code=process.returncode,summary=summary,render_or_route_issues=len(issues),result=result)
        rows.append(row);print(json.dumps(row),flush=True)
        if process.returncode or summary.get('FAIL') or issues:
            (ROOT/'qa'/'fix-summary.json').write_text(json.dumps(dict(total_checks=sum(sum(r['summary'].values()) for r in rows),passed=sum(r['summary'].get('PASS',0) for r in rows),failed=max(1,sum(r['summary'].get('FAIL',0) for r in rows)),suites=rows),indent=2),encoding='utf-8')
            print('Failed; see '+str(log),flush=True)
            return 1
    total=sum(row['summary'].get('PASS',0) for row in rows)
    result=dict(total_checks=total,passed=total,failed=0,suites=rows)
    (ROOT/'qa'/'fix-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('All '+str(total)+' isolated checks passed.',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
