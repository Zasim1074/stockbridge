from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate(db: Session, statement, page: int, size: int):
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    items = db.scalars(statement.offset((page - 1) * size).limit(size)).all()
    return {"items": items, "page": page, "size": size, "total": total}
