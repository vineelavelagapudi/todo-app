from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import Task, User
from ..schemas import Status, TaskCreate, TaskOut, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _get_owned(db: Session, task_id: int, user: User) -> Task:
    t = db.get(Task, task_id)
    if not t or t.owner_id != user.id:
        raise HTTPException(404, "Task not found")  # 404 (not 403) so we don't leak existence
    return t


@router.get("", response_model=list[TaskOut])
def list_tasks(status: Status | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Task).where(Task.owner_id == user.id).order_by(Task.id.desc())
    if status:
        q = q.where(Task.status == status)
    return db.scalars(q).all()


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _get_owned(db, task_id, user)


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = Task(**body.model_dump(), owner_id=user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.put("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = _get_owned(db, task_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        if k in ("title", "status") and v is None:
            continue  # these columns are NOT NULL
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    return t


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.delete(_get_owned(db, task_id, user))
    db.commit()
    return Response(status_code=204)
