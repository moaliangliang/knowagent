import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_admin
from app.db.models import Group, User, Document, user_group, document_group
from app.db.session import get_db

router = APIRouter()


class CreateGroupRequest(BaseModel):
    name: str
    description: str = ""


class UpdateGroupRequest(BaseModel):
    name: str | None = None
    description: str | None = None


@router.get("/groups")
def list_groups(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    groups = db.query(Group).order_by(Group.created_at.desc()).all()
    result = []
    for g in groups:
        member_count = (
            db.query(user_group).filter(user_group.c.group_id == g.id).count()
        )
        result.append({
            "id": str(g.id),
            "name": g.name,
            "description": g.description,
            "member_count": member_count,
            "created_at": g.created_at.isoformat() if g.created_at else "",
        })
    return result


@router.post("/groups")
def create_group(
    req: CreateGroupRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    existing = db.query(Group).filter(Group.name == req.name).first()
    if existing:
        raise HTTPException(status_code=409, detail="Group name already exists")

    group = Group(name=req.name, description=req.description)
    db.add(group)
    db.commit()
    return {
        "id": str(group.id),
        "name": group.name,
        "description": group.description,
    }


@router.put("/groups/{group_id}")
def update_group(
    group_id: str,
    req: UpdateGroupRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    if req.name is not None:
        group.name = req.name
    if req.description is not None:
        group.description = req.description
    db.commit()
    return {"id": str(group.id), "name": group.name, "description": group.description}


@router.delete("/groups/{group_id}")
def delete_group(
    group_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    db.execute(user_group.delete().where(user_group.c.group_id == group.id))
    db.execute(document_group.delete().where(document_group.c.group_id == group.id))
    db.delete(group)
    db.commit()
    return {"status": "deleted"}


@router.get("/groups/{group_id}/members")
def list_group_members(
    group_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    rows = db.execute(
        user_group.select().where(user_group.c.group_id == group.id)
    ).fetchall()
    user_ids = [str(row.user_id) for row in rows]
    users = db.query(User).filter(User.id.in_(user_ids)).all() if user_ids else []
    return [
        {
            "id": str(u.id),
            "username": u.username,
            "display_name": u.display_name,
        }
        for u in users
    ]


@router.post("/groups/{group_id}/members")
def add_group_member(
    group_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    existing = db.execute(
        user_group.select().where(
            user_group.c.group_id == group.id,
            user_group.c.user_id == user.id,
        )
    ).first()
    if existing:
        return {"status": "already_member"}

    db.execute(user_group.insert().values(group_id=group.id, user_id=user.id))
    db.commit()
    return {"status": "added"}


@router.delete("/groups/{group_id}/members/{user_id}")
def remove_group_member(
    group_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    db.execute(
        user_group.delete().where(
            user_group.c.group_id == group_id,
            user_group.c.user_id == user_id,
        )
    )
    db.commit()
    return {"status": "removed"}
