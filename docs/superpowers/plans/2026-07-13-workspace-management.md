# Workspace Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add owner-isolated workspace create, rename, and safe-delete flows to the existing dashboard, and render the preference load button as a blue primary action.

**Architecture:** Extend the existing workspace schema/service/router boundary without adding tables or migrations. Keep workspace UI state inside `DashboardView.vue`, reuse `handleWorkspaceChange` to clear workspace-scoped state, and reject deletion unless the owner has another workspace and the target contains no documents or conversations.

**Tech Stack:** FastAPI, Pydantic v2, SQLModel, Vue 3, Element Plus, Pinia, pytest, Vitest

---

## File Map

- `backend/app/schemas/workspace.py`: normalize and validate create/update names.
- `backend/app/services/workspaces.py`: rename workspaces and enforce safe deletion invariants.
- `backend/app/api/workspaces.py`: expose owner-isolated `PATCH` and `DELETE` endpoints.
- `backend/tests/test_workspaces_api.py`: verify validation, isolation, conflicts, and successful deletion.
- `frontend/src/views/DashboardView.vue`: render controls/dialogs, call APIs, and synchronize workspace-scoped state.
- `frontend/tests/dashboard-view.spec.ts`: verify visual button type and create/rename/delete behavior.

### Task 1: Workspace API lifecycle and deletion safety

**Files:**
- Modify: `backend/tests/test_workspaces_api.py`
- Modify: `backend/app/schemas/workspace.py`
- Modify: `backend/app/services/workspaces.py`
- Modify: `backend/app/api/workspaces.py`

- [ ] **Step 1: Write failing API tests**

Add tests that log in through the real API and assert these behaviors:

```python
def _login_headers(client, *, email="admin@example.com", password="Password123!"):
    payload = client.post("/api/auth/login", json={"email": email, "password": password}).json()
    return {"Authorization": f"Bearer {payload['access_token']}"}, payload


def test_workspace_names_are_trimmed_and_validated(client):
    headers, _ = _login_headers(client)
    created = client.post("/api/workspaces", headers=headers, json={"name": "  课程复习  "})
    assert created.status_code == 201
    assert created.json()["name"] == "课程复习"
    assert client.post("/api/workspaces", headers=headers, json={"name": "   "}).status_code == 422
    assert client.post("/api/workspaces", headers=headers, json={"name": "x" * 121}).status_code == 422


def test_owner_can_rename_workspace_but_another_user_cannot(client):
    headers, _ = _login_headers(client)
    workspace = client.post("/api/workspaces", headers=headers, json={"name": "旧名称"}).json()
    renamed = client.patch(
        f"/api/workspaces/{workspace['id']}", headers=headers, json={"name": "  新名称  "}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "新名称"

    registered = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {registered['access_token']}"}
    denied = client.patch(
        f"/api/workspaces/{workspace['id']}", headers=other_headers, json={"name": "越权"}
    )
    assert denied.status_code == 404
    assert denied.json()["detail"] == "Workspace not found"


def test_delete_workspace_rejects_last_and_non_empty_workspaces(client):
    headers, login = _login_headers(client)
    last_id = login["current_workspace"]["id"]
    assert client.delete(f"/api/workspaces/{last_id}", headers=headers).status_code == 409

    extra = client.post("/api/workspaces", headers=headers, json={"name": "资料库"}).json()
    client.post(
        f"/api/workspaces/{extra['id']}/conversations",
        headers=headers,
        json={"title": "复习"},
    )
    blocked = client.delete(f"/api/workspaces/{extra['id']}", headers=headers)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Workspace is not empty"
    assert client.get(f"/api/workspaces/{extra['id']}/conversations", headers=headers).status_code == 200


def test_delete_workspace_rejects_documents_without_removing_them(client):
    headers, _ = _login_headers(client)
    extra = client.post("/api/workspaces", headers=headers, json={"name": "文档资料"}).json()
    uploaded = client.post(
        f"/api/workspaces/{extra['id']}/documents/upload",
        headers=headers,
        files=[("files", ("notes.txt", b"retrieval practice", "text/plain"))],
    )
    assert uploaded.status_code == 201
    blocked = client.delete(f"/api/workspaces/{extra['id']}", headers=headers)
    assert blocked.status_code == 409
    documents = client.get(f"/api/workspaces/{extra['id']}/documents", headers=headers).json()
    assert len(documents["items"]) == 1


def test_owner_can_delete_an_empty_workspace(client):
    headers, _ = _login_headers(client)
    workspace = client.post("/api/workspaces", headers=headers, json={"name": "临时"}).json()
    response = client.delete(f"/api/workspaces/{workspace['id']}", headers=headers)
    assert response.status_code == 204
    ids = {item["id"] for item in client.get("/api/workspaces", headers=headers).json()["items"]}
    assert workspace["id"] not in ids
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest backend/tests/test_workspaces_api.py -q`

Expected: failures for whitespace normalization plus missing `PATCH` and `DELETE` routes.

- [ ] **Step 3: Implement validated schemas**

Use one shared name model so create and rename cannot diverge:

```python
from pydantic import BaseModel, field_validator


class WorkspaceNameRequest(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Workspace name is required")
        if len(normalized) > 120:
            raise ValueError("Workspace name must be at most 120 characters")
        return normalized


class WorkspaceCreate(WorkspaceNameRequest):
    pass


class WorkspaceUpdate(WorkspaceNameRequest):
    pass
```

- [ ] **Step 4: Implement service operations**

Add explicit service functions using SQLite as the source of truth:

```python
from backend.app.models.conversation import Conversation
from backend.app.models.document import Document


def rename_workspace(session: Session, *, workspace: Workspace, name: str) -> Workspace:
    workspace.name = name
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return workspace


def delete_empty_workspace(session: Session, *, workspace: Workspace) -> None:
    owned_count = len(list_workspaces_for_owner(session, owner_user_id=workspace.owner_user_id))
    if owned_count <= 1:
        raise ValueError("Cannot delete the last workspace")
    has_document = session.exec(select(Document.id).where(Document.workspace_id == workspace.id)).first()
    has_conversation = session.exec(
        select(Conversation.id).where(Conversation.workspace_id == workspace.id)
    ).first()
    if has_document is not None or has_conversation is not None:
        raise ValueError("Workspace is not empty")
    session.delete(workspace)
    session.commit()
```

- [ ] **Step 5: Implement owner-isolated routes**

Import `HTTPException`, `Response`, `WorkspaceUpdate`, `delete_empty_workspace`, `get_workspace_for_owner`, and `rename_workspace`, then add:

```python
@router.patch("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
def patch_workspace(
    workspace_id: int,
    payload: WorkspaceUpdate,
    request: Request,
) -> WorkspaceResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(
            session, workspace_id=workspace_id, owner_user_id=user.id
        )
        if workspace is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return _workspace_payload(rename_workspace(session, workspace=workspace, name=payload.name))


@router.delete("/workspaces/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: int, request: Request) -> Response:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(
            session, workspace_id=workspace_id, owner_user_id=user.id
        )
        if workspace is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            delete_empty_workspace(session, workspace=workspace)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)
```

- [ ] **Step 6: Run tests and verify GREEN**

Run: `python -m pytest backend/tests/test_workspaces_api.py -q`

Expected: all workspace API tests pass.

- [ ] **Step 7: Commit backend lifecycle**

```powershell
git add backend/app/schemas/workspace.py backend/app/services/workspaces.py backend/app/api/workspaces.py backend/tests/test_workspaces_api.py
git commit -m "feat: add safe workspace lifecycle APIs"
```

### Task 2: Dashboard workspace controls and preference button styling

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write failing component tests**

Update the stubs so button styling and dialog content are observable:

```typescript
'el-button': {
  props: ['type', 'disabled', 'loading'],
  template: '<button v-bind="$attrs" :data-type="type" :disabled="disabled"><slot /></button>',
},
'el-dialog': {
  props: ['modelValue', 'title'],
  template: '<div v-if="modelValue"><h2>{{ title }}</h2><slot /><slot name="footer" /></div>',
},
```

Add focused tests that assert:

```typescript
test('renders workspace actions and primary preference load button', async () => {
  mockedApi.get.mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  const wrapper = mountDashboard()
  await flushPromises()
  expect(wrapper.text()).toContain('新建')
  expect(wrapper.text()).toContain('重命名')
  expect(wrapper.text()).toContain('删除')
  const loadButton = wrapper.find('[data-testid="load-preferences"]')
  expect(loadButton.attributes('data-type')).toBe('primary')
})

test('creates a workspace and switches to it', async () => {
  mockedApi.get.mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.post.mockResolvedValueOnce({ data: createSecondWorkspace() })
  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).openCreateWorkspaceDialog()
  ;(wrapper.vm as any).workspaceNameDraft = 'Workspace 2'
  await (wrapper.vm as any).submitWorkspace()
  await flushPromises()
  expect(mockedApi.post).toHaveBeenCalledWith('/workspaces', { name: 'Workspace 2' }, expect.any(Object))
  expect((wrapper.vm as any).selectedWorkspaceId).toBe(2)
  expect(useSessionStore().currentWorkspace?.id).toBe(2)
})

test('renames the current workspace in the list and session', async () => {
  mockedApi.get.mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.patch.mockResolvedValueOnce({ data: { ...createWorkspace(), name: '课程资料' } })
  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).openRenameWorkspaceDialog()
  ;(wrapper.vm as any).workspaceNameDraft = '课程资料'
  await (wrapper.vm as any).submitWorkspace()
  expect((wrapper.vm as any).workspaces[0].name).toBe('课程资料')
  expect(useSessionStore().currentWorkspace?.name).toBe('课程资料')
})

test('deletes an empty workspace and switches without clearing state on rejection', async () => {
  mockedApi.get.mockResolvedValueOnce({ data: { items: [createWorkspace(), createSecondWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.delete.mockResolvedValueOnce({})
  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).selectedWorkspaceId = 2
  useSessionStore().currentWorkspace = createSecondWorkspace()
  await (wrapper.vm as any).deleteCurrentWorkspace()
  expect((wrapper.vm as any).selectedWorkspaceId).toBe(1)

  mockedApi.delete.mockRejectedValueOnce({ response: { data: { detail: 'Workspace is not empty' } } })
  ;(wrapper.vm as any).searchKeyword = 'keep-me'
  await (wrapper.vm as any).deleteCurrentWorkspace()
  expect((wrapper.vm as any).searchKeyword).toBe('keep-me')
  expect((wrapper.vm as any).workspaceErrorMessage).toBe('Workspace is not empty')
})
```

- [ ] **Step 2: Run tests and verify RED**

Run from `frontend`: `npm.cmd test -- --run tests/dashboard-view.spec.ts`

Expected: failures because workspace actions/state methods and the primary load-button test hook do not exist.

- [ ] **Step 3: Implement controls and dialogs**

Under the workspace selector, render a three-column `.workspace-actions` row with `新建`, `重命名`, and danger `删除` buttons. Add one name dialog reused for create/rename and one delete confirmation dialog. Disable rename/delete when no workspace is selected and disable deletion while a request is active.

Add refs for dialog mode, draft, errors, and request states. Implement:

```typescript
function openCreateWorkspaceDialog() {
  workspaceDialogMode.value = 'create'
  workspaceNameDraft.value = ''
  workspaceErrorMessage.value = ''
  isWorkspaceDialogOpen.value = true
}

function openRenameWorkspaceDialog() {
  const current = workspaces.value.find((item) => item.id === selectedWorkspaceId.value)
  if (!current) return
  workspaceDialogMode.value = 'rename'
  workspaceNameDraft.value = current.name
  workspaceErrorMessage.value = ''
  isWorkspaceDialogOpen.value = true
}
```

`submitWorkspace` trims the draft, calls `POST /workspaces` or `PATCH /workspaces/{id}`, synchronizes `workspaces`, `selectedWorkspaceId`, and `session.currentWorkspace`, then closes the dialog. Creating calls `handleWorkspaceChange(newId)` so all prior workspace state is cleared before loading documents.

`deleteCurrentWorkspace` calls `DELETE /workspaces/{id}` and mutates no local state until it succeeds. On success, remove the deleted item, select the first remaining workspace, and call `handleWorkspaceChange(nextId)`. On failure, preserve all current workspace state and show `extractErrorMessage(error, '无法删除工作区。')` inside the workspace panel.

- [ ] **Step 4: Make preference load action blue and stabilize layout**

Set the load button to `type="primary"`, add `data-testid="load-preferences"`, and add scoped styles:

```css
.workspace-actions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
}

.workspace-actions :deep(.el-button) {
  width: 100%;
  min-width: 0;
  margin: 0;
  white-space: normal;
}
```

Do not alter the wider dashboard layout in this task; the screenshot overflow is a separate responsive-layout concern outside the approved workspace specification.

- [ ] **Step 5: Run component tests and verify GREEN**

Run from `frontend`: `npm.cmd test -- --run tests/dashboard-view.spec.ts`

Expected: all dashboard component tests pass.

- [ ] **Step 6: Commit frontend controls**

```powershell
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: add workspace management controls"
```

### Task 3: Delivery verification

**Files:**
- Verify only; no planned production edits.

- [ ] **Step 1: Run the unified quality gate**

Run: `powershell -ExecutionPolicy Bypass -File .\scripts\verify.ps1`

Expected: Ruff reports zero errors, all backend tests pass, all frontend tests pass, and the Vite production build succeeds.

- [ ] **Step 2: Perform local API smoke checks**

With the local server running, log in, create an empty workspace, rename it, delete it, and verify the final workspace list still contains the default workspace. Attempt to delete the default workspace and confirm HTTP 409.

- [ ] **Step 3: Perform browser smoke checks**

At `http://127.0.0.1:5173/app`, verify the three workspace actions appear below the selector, new workspace creation auto-switches, rename updates the selector, safe delete switches back, non-empty/last-workspace errors remain visible, and both preference buttons are blue.

- [ ] **Step 4: Record final result**

If verification requires no code changes, report the two feature commits and the quality-gate result. If verification reveals a defect, add one failing regression test, implement only that fix, rerun `scripts/verify.ps1`, and commit the tested correction separately.
