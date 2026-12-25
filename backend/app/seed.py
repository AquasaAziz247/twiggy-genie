import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import dataset
from app.database import engine
from app.models import Dish, Restaurant


def upsert(session: Session, model, rows: list[dict]) -> None:
    statement = insert(model)
    changes = {c.name: statement.excluded[c.name] for c in model.__table__.columns if c.name != "id"}
    session.execute(statement.on_conflict_do_update(index_elements=["id"], set_=changes), rows)


def seed(folder: Path) -> None:
    restaurants, dishes = dataset.load_dataset(folder)
    with Session(engine) as session, session.begin():
        upsert(session, Restaurant, [r.model_dump() for r in restaurants])
        upsert(session, Dish, [d.model_dump() for d in dishes])
    with Session(engine) as session:
        for model in (Restaurant, Dish):
            count = session.scalar(select(func.count()).select_from(model))
            print(model.__tablename__, count)


if __name__ == "__main__":
    seed(Path(sys.argv[1]))