import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import require_admin
from app.db.models import Organization, Group, organization_group
from app.db.session import get_db

router = APIRouter()


class CreateOrgRequest(BaseModel):
    name: str
    parent_id: str | None = None
    description: str = ""


class UpdateOrgRequest(BaseModel):
    name: str | None = None
    parent_id: str | None = None
    description: str | None = None


def _serialize_tree(org: Organization) -> dict:
    node = {
        "id": str(org.id),
        "name": org.name,
        "parent_id": str(org.parent_id) if org.parent_id else None,
        "description": org.description,
        "children": [],
    }
    if hasattr(org, "children") and org.children:
        node["children"] = [_serialize_tree(c) for c in org.children]
    return node


@router.get("/organizations/tree")
def get_org_tree(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    """Return full org tree with roots at top level."""
    roots = db.query(Organization).filter(Organization.parent_id.is_(None)).all()
    return [_serialize_tree(r) for r in roots]


@router.get("/organizations")
def list_organizations(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    orgs = db.query(Organization).order_by(Organization.created_at.desc()).all()
    result = []
    for o in orgs:
        joined = db.execute(
            organization_group.select().where(organization_group.c.org_id == o.id)
        ).fetchall()
        group_ids = [str(row.group_id) for row in joined]

        parent_name = None
        if o.parent_id:
            parent = db.query(Organization).filter(Organization.id == o.parent_id).first()
            if parent:
                parent_name = parent.name

        result.append({
            "id": str(o.id),
            "name": o.name,
            "parent_id": str(o.parent_id) if o.parent_id else None,
            "parent_name": parent_name,
            "description": o.description,
            "group_ids": group_ids,
            "created_at": o.created_at.isoformat() if o.created_at else "",
        })
    return result


@router.post("/organizations")
def create_organization(
    req: CreateOrgRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    parent = None
    if req.parent_id:
        parent = db.query(Organization).filter(Organization.id == req.parent_id).first()
        if not parent:
            raise HTTPException(status_code=404, detail="Parent org not found")

    org = Organization(name=req.name, parent_id=uuid.UUID(req.parent_id) if req.parent_id else None, description=req.description)
    db.add(org)
    db.commit()
    return {
        "id": str(org.id),
        "name": org.name,
        "parent_id": str(org.parent_id) if org.parent_id else None,
        "description": org.description,
    }


@router.put("/organizations/{org_id}")
def update_organization(
    org_id: str,
    req: UpdateOrgRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if req.name is not None:
        org.name = req.name
    if req.parent_id is not None:
        if req.parent_id == org_id:
            raise HTTPException(status_code=400, detail="Cannot set self as parent")
        org.parent_id = uuid.UUID(req.parent_id)
    if req.description is not None:
        org.description = req.description
    db.commit()
    return {"id": str(org.id), "name": org.name, "parent_id": str(org.parent_id) if org.parent_id else None}


@router.delete("/organizations/{org_id}")
def delete_organization(
    org_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Detach children
    db.query(Organization).filter(Organization.parent_id == org.id).update(
        {"parent_id": None}
    )
    db.delete(org)
    db.commit()
    return {"status": "deleted"}


# ── 策略绑定：组织和用户组 ──


@router.get("/organizations/{org_id}/groups")
def get_org_groups(
    org_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    rows = db.execute(
        organization_group.select().where(organization_group.c.org_id == org.id)
    ).fetchall()
    group_ids = [str(row.group_id) for row in rows]
    groups = db.query(Group).filter(Group.id.in_(group_ids)).all() if group_ids else []
    return [
        {"id": str(g.id), "name": g.name, "description": g.description}
        for g in groups
    ]


@router.post("/organizations/{org_id}/groups")
def bind_org_group(
    org_id: str,
    group_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    existing = db.execute(
        organization_group.select().where(
            organization_group.c.org_id == org.id,
            organization_group.c.group_id == group.id,
        )
    ).first()
    if existing:
        return {"status": "already_bound"}

    db.execute(organization_group.insert().values(org_id=org.id, group_id=group.id))
    db.commit()
    return {"status": "bound"}


@router.delete("/organizations/{org_id}/groups/{group_id}")
def unbind_org_group(
    org_id: str,
    group_id: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
):
    db.execute(
        organization_group.delete().where(
            organization_group.c.org_id == org_id,
            organization_group.c.group_id == group_id,
        )
    )
    db.commit()
    return {"status": "unbound"}
