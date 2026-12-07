from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset
from ..schemas import DatasetResponse

router = APIRouter(prefix="/datasets", dependencies=[Depends(operator)])


@router.get("", response_model=list[DatasetResponse])
def datasets(db: Session = Depends(database)):
    return db.scalars(select(Dataset).order_by(Dataset.name, Dataset.id)).all()
