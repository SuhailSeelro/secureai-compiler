from sqlalchemy.orm import Session
from app.models.models import Activity, Setting


def log_activity(db: Session, kind: str, message: str):
    db.add(Activity(kind=kind, message=message[:300]))
    db.commit()
    extra = db.query(Activity).order_by(Activity.id.desc()).offset(500).all()  # keep the log bounded
    for a in extra:
        db.delete(a)
    if extra:
        db.commit()


def get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(Setting, key)
    return row.value if row else default


def put_setting(db: Session, key: str, value: str):
    row = db.get(Setting, key)
    if row:
        row.value = value
    else:
        db.add(Setting(key=key, value=value))
    db.commit()
