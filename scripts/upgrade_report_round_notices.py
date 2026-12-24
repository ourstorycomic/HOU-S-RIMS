"""Upgrade only exact unsent legacy report notices; dry run unless --apply."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from models import db
from report_notices import upgrade_pending_notices

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    with app.app_context():
        result = upgrade_pending_notices()
        if args.apply:
            db.session.commit()
        else:
            db.session.rollback()
        print(json.dumps(dict(applied=args.apply, **result)))
