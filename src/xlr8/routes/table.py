from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from xlr8.db import get_session
from xlr8.models.schemas import TableData, TableRef
from xlr8.services import crud
from xlr8.services.table import load_table

router = APIRouter(prefix="/table", tags=["table"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/open", response_model=TableData)
def open_table(body: TableRef, session: SessionDep):
    table = crud.get_table(session, body.table_id)
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
    try:
        df = load_table(table)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table file not found")
    return TableData(columns=df.columns, rows=df.rows())
