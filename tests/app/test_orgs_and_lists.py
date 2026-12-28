from __future__ import annotations

import io

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import User


async def _login(client: httpx.AsyncClient, username: str, password: str) -> dict[str, object]:
    resp = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200
    return resp.json()


async def test_org_lifecycle_invites_and_member_management(
    api_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")

    # Non-superadmin cannot create org
    await _login(api_client, "alice", "secret")
    denied = await api_client.post("/api/v1/orgs", json={"slug": "acm", "name": "ACM"})
    assert denied.status_code == 403

    # Superadmin cannot create org with reserved slug 'personal'
    await _login(api_client, "rootadmin", "admin-password")
    reserved = await api_client.post(
        "/api/v1/orgs",
        json={"slug": "personal", "name": "Personal"},
    )
    assert reserved.status_code == 400
    assert reserved.json()["error"]["code"] == "ORG_SLUG_RESERVED"

    # Superadmin creates org
    created = await api_client.post(
        "/api/v1/orgs",
        json={"slug": "acm-2026", "name": "ACM 集训队", "description": "2026 级"},
    )
    assert created.status_code == 201
    org_id = created.json()["id"]

    # Create approval-required invite
    inv_resp = await api_client.post(
        f"/api/v1/orgs/{org_id}/invites",
        json={"require_approval": True, "max_uses": 5},
    )
    assert inv_resp.status_code == 201
    code = inv_resp.json()["code"]

    # Alice joins with invite -> pending
    alice = await _login(api_client, "alice", "secret")
    join_resp = await api_client.post(
        f"/api/v1/invites/{code}/join",
        json={"display_name": "爱丽丝", "student_id": "2026001"},
    )
    assert join_resp.status_code == 200
    assert join_resp.json()["membership_status"] == "pending"

    # Pending user cannot view org yet
    assert (await api_client.get(f"/api/v1/orgs/{org_id}")).status_code == 403

    # Superadmin approves alice & promotes to org_admin
    await _login(api_client, "rootadmin", "admin-password")
    members = await api_client.get(f"/api/v1/orgs/{org_id}/members", params={"status": "pending"})
    assert members.status_code == 200
    assert members.json()["total"] == 1

    approve = await api_client.patch(
        f"/api/v1/orgs/{org_id}/members/{alice['id']}",
        json={"status": "active", "role": "org_admin"},
    )
    assert approve.status_code == 200
    assert approve.json()["role"] == "org_admin"

    # Alice can now manage the org (update name, create invite)
    await _login(api_client, "alice", "secret")
    upd = await api_client.patch(f"/api/v1/orgs/{org_id}", json={"name": "ACM 2026 集训队"})
    assert upd.status_code == 200
    assert upd.json()["name"] == "ACM 2026 集训队"

    # OrgAdmin cannot toggle is_active (superadmin only)
    forbid_active = await api_client.patch(f"/api/v1/orgs/{org_id}", json={"is_active": False})
    assert forbid_active.status_code == 403


async def test_org_and_member_pagination(
    api_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")
    await _login(api_client, "alice", "secret")
    await _login(api_client, "rootadmin", "admin-password")

    org_ids = []
    for i in range(3):
        resp = await api_client.post(
            "/api/v1/orgs", json={"slug": f"org-{i}", "name": f"Org {i}"}
        )
        assert resp.status_code == 201
        org_ids.append(resp.json()["id"])

    first = await api_client.get("/api/v1/orgs", params={"page": 1, "page_size": 2})
    assert first.status_code == 200
    body = first.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert [o["id"] for o in body["items"]] == org_ids[:2]

    second = await api_client.get("/api/v1/orgs", params={"page": 2, "page_size": 2})
    assert [o["id"] for o in second.json()["items"]] == org_ids[2:]

    # Non-superadmin paginated list only includes own active orgs
    for oid in org_ids[:2]:
        await api_client.post(
            f"/api/v1/orgs/{oid}/members",
            json={"sdut_username": "alice", "role": "member"},
        )
    await _login(api_client, "alice", "secret")
    mine = await api_client.get("/api/v1/orgs", params={"page": 2, "page_size": 1})
    assert mine.status_code == 200
    assert mine.json()["total"] == 2
    assert [o["id"] for o in mine.json()["items"]] == [org_ids[1]]

    # Members pagination (alice + u1, u2, u3 in org 0)
    await _login(api_client, "rootadmin", "admin-password")
    oid = org_ids[0]
    for name in ("u1", "u2", "u3"):
        resp = await api_client.post(
            f"/api/v1/orgs/{oid}/members",
            json={"sdut_username": name, "role": "member"},
        )
        assert resp.status_code == 201

    m_page = await api_client.get(
        f"/api/v1/orgs/{oid}/members", params={"page": 2, "page_size": 3}
    )
    assert m_page.status_code == 200
    m_body = m_page.json()
    assert m_body["total"] == 4
    assert len(m_body["items"]) == 1
    assert m_body["items"][0]["sdut_username"] == "u3"


async def test_batch_member_import_csv_and_xlsx(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")
    # Pre-login alice so she already exists globally
    await _login(api_client, "alice", "secret")
    await _login(api_client, "rootadmin", "admin-password")
    org_resp = await api_client.post("/api/v1/orgs", json={"slug": "cs101", "name": "CS101"})
    org_id = org_resp.json()["id"]

    csv_content = (
        "sdut_username,姓名,学号\n"
        "alice,爱丽丝,20260001\n"
        "new_stu_1,张三,20260002\n"
        "new_stu_1,重复行,20260002\n"
        ",缺用户名,20260003\n"
    ).encode()

    preview = await api_client.post(
        f"/api/v1/orgs/{org_id}/members/import/preview",
        files={"file": ("students.csv", csv_content, "text/csv")},
    )
    assert preview.status_code == 200
    p_data = preview.json()
    assert len(p_data["to_create"]) == 1
    assert p_data["to_create"][0]["sdut_username"] == "new_stu_1"
    assert len(p_data["to_link"]) == 1
    assert p_data["to_link"][0]["sdut_username"] == "alice"
    assert len(p_data["skipped"]) == 2

    commit = await api_client.post(
        f"/api/v1/orgs/{org_id}/members/import/commit",
        json={"preview_token": p_data["preview_token"], "include_existing": True},
    )
    assert commit.status_code == 200
    assert commit.json() == {"created_count": 1, "linked_count": 1, "skipped_count": 2}

    # Verify placeholder user in DB
    new_user = (
        await db_session.execute(select(User).where(User.sdut_username == "new_stu_1"))
    ).scalar_one()
    assert new_user.status == "placeholder"

    # Also test .xlsx upload
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["username", "real_name", "student_id"])
    ws.append(["new_stu_2", "李四", "20260004"])
    ws.append(["alice", "爱丽丝", "20260001"])  # already in org -> skipped
    buf = io.BytesIO()
    wb.save(buf)

    xlsx_preview = await api_client.post(
        f"/api/v1/orgs/{org_id}/members/import/preview",
        files={
            "file": (
                "roster.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xlsx_preview.status_code == 200
    xp = xlsx_preview.json()
    assert len(xp["to_create"]) == 1
    assert len(xp["skipped"]) == 1


async def test_problem_list_crud_clone_and_items(
    api_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "superadmin_usernames", "rootadmin")
    alice = await _login(api_client, "alice", "secret")
    await _login(api_client, "rootadmin", "admin-password")

    org_resp = await api_client.post("/api/v1/orgs", json={"slug": "algo", "name": "算法课"})
    org_id = org_resp.json()["id"]
    inv = (await api_client.post(f"/api/v1/orgs/{org_id}/invites", json={})).json()["code"]

    # Alice joins and becomes org_admin
    await _login(api_client, "alice", "secret")
    await api_client.post(f"/api/v1/invites/{inv}/join")
    await _login(api_client, "rootadmin", "admin-password")
    await api_client.patch(
        f"/api/v1/orgs/{org_id}/members/{alice['id']}",
        json={"role": "org_admin"},
    )

    # Superadmin creates global list & populates items
    g_list = (
        await api_client.post(
            "/api/v1/problem-lists",
            json={"org_id": None, "title": "全局入门题单", "description": "基础"},
        )
    ).json()
    gid = g_list["id"]
    replaced = await api_client.put(
        f"/api/v1/problem-lists/{gid}/items",
        json={
            "items": [
                {
                    "source": "SDUTOJ",
                    "problem_id": "1000",
                    "title": "A+B",
                    "specialty": "入门",
                    "topic": "顺序",
                },
                {
                    "source": "CodeForces",
                    "problem_id": "4A",
                    "title": "Watermelon",
                    "specialty": "入门",
                    "topic": "分支",
                },
            ]
        },
    )
    assert replaced.status_code == 200
    assert len(replaced.json()["items"]) == 2

    # OrgAdmin cannot edit global list directly, but can clone it to her org
    await _login(api_client, "alice", "secret")
    assert (
        await api_client.patch(f"/api/v1/problem-lists/{gid}", json={"title": "篡改"})
    ).status_code == 403

    cloned = await api_client.post(
        f"/api/v1/problem-lists/{gid}/clone",
        json={"target_org_id": org_id, "title": "算法课定制题单"},
    )
    assert cloned.status_code == 201
    cid = cloned.json()["id"]
    assert cloned.json()["org_id"] == org_id
    assert cloned.json()["cloned_from_id"] == gid
    assert len(cloned.json()["items"]) == 2

    # OrgAdmin can edit and delete her org's cloned list
    assert (
        await api_client.patch(f"/api/v1/problem-lists/{cid}", json={"title": "算法课第1周"})
    ).status_code == 200
    assert (await api_client.delete(f"/api/v1/problem-lists/{cid}")).status_code == 200
