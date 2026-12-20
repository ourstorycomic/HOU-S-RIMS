"""Explicitly scoped demo reset. Never runs without --batch-id and --confirm-demo-reset."""
import argparse,json,sys,os
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch-id',type=int,required=True);parser.add_argument('--confirm-demo-reset',action='store_true');args=parser.parse_args()
    if not args.confirm_demo_reset or os.getenv('APP_ENV')=='production':parser.error('Demo reset is disabled without confirmation and in production.')
    from app import app
    if os.getenv('APP_ENV')=='production':parser.error('Demo reset is disabled in production.')
    from models import db,Batch
    from API.routes.batches import cascade_delete_batch_data
    with app.app_context():
        if not db.session.get(Batch,args.batch_id):raise SystemExit('Batch does not exist.')
        backup=ROOT/'scratch'/('backup_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json');backup.parent.mkdir(exist_ok=True)
        # Export every table to preserve dependencies and audit context, before the scoped mutation.
        payload={table.name:[dict(row) for row in db.session.execute(db.select(table)).mappings()] for table in db.metadata.sorted_tables}
        backup.write_text(json.dumps(payload,ensure_ascii=False,default=str,indent=2),encoding='utf-8')
        cascade_delete_batch_data(args.batch_id);db.session.commit()
        print('Reset selected demo batch; backup:',backup)
if __name__=='__main__':main()
