# Dashboard QA Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a minimal dashboard QA panel that lets a workspace user ask one grounded question, optionally scope it to the current document, and inspect traceable citations through the existing document detail flow.

**Architecture:** Keep this round entirely inside the current frontend surface. Extend the existing frontend API module with QA request and response types, add a small amount of local QA state to `DashboardView.vue`, and reuse the current detail drawer and search-result shape for citation tracing instead of introducing a new route, store, or chat surface.

**Tech Stack:** Vue 3, TypeScript, Axios, Element Plus, Vitest, Vue Test Utils

---

## File Structure

- `frontend/src/api.ts`
  Responsibility: define frontend QA request and response types and expose a single helper for the existing backend QA endpoint.
- `frontend/src/views/DashboardView.vue`
  Responsibility: render the QA card, manage local QA state, submit questions, show grounded or refusal results, reset state on workspace changes, and reuse existing document-detail behavior for citation navigation.
- `frontend/tests/dashboard-view.spec.ts`
  Responsibility: verify successful QA rendering, refusal rendering, current-document scoping, workspace reset behavior, and request-failure messaging.

### Task 1: Add the QA API Contract and the First Grounded Answer Flow

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
function createQACitation(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    chunk_id: '9:0',
    document_id: 9,
    workspace_id: 1,
    filename: 'notes.md',
    storage_path: 'workspaces/1/documents/9/original/notes.md',
    excerpt: 'Retrieval practice strengthens long-term memory.',
    score: 0.91,
    section_heading: 'Chapter 4',
    section_index: 0,
    metadata: {
      document_path: 'workspaces/1/documents/9/original/notes.md',
    },
    ...overrides,
  }
}

function createQAResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    question: 'What does the document say about retrieval practice?',
    answer: 'Retrieval practice strengthens long-term memory.',
    grounded: true,
    reason: null,
    citations: [createQACitation()],
    ...overrides,
  }
}

test('asks a workspace question and renders the grounded answer with citations', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createQAResponse(),
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What does the document say about retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/qa/ask',
    {
      question: 'What does the document say about retrieval practice?',
      mode: 'hybrid',
    },
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).qaResult.answer).toBe('Retrieval practice strengthens long-term memory.')
  expect(wrapper.text()).toContain('Retrieval practice strengthens long-term memory.')
  expect(wrapper.text()).toContain('notes.md')
})

test('does not send a QA request for a blank question', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = '   '
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect(mockedApi.post).not.toHaveBeenCalled()
  expect((wrapper.vm as any).qaResult).toBeNull()
})
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: FAIL because `DashboardView.vue` does not expose `qaQuestion` or `askDashboardQuestion`, and the QA result UI does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```ts
export type QACitation = {
  chunk_id: string
  document_id: number
  workspace_id: number
  filename: string
  storage_path: string
  excerpt: string
  score: number
  section_heading: string
  section_index: number
  metadata: Record<string, unknown>
}

export type QAAskRequest = {
  question: string
  mode?: 'hybrid' | 'semantic' | 'keyword'
  document_id?: number
}

export type QAAskResponse = {
  question: string
  answer: string
  grounded: boolean
  reason: string | null
  citations: QACitation[]
}

export async function askWorkspaceQuestion(
  workspaceId: number,
  payload: QAAskRequest,
  accessToken: string,
) {
  const { data } = await api.post<QAAskResponse>(`/workspaces/${workspaceId}/qa/ask`, payload, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })
  return data
}
```

```vue
<section class="qa-shell">
  <div class="qa-shell__header">
    <div>
      <p class="eyebrow">Knowledge QA</p>
      <h3>Grounded answer</h3>
    </div>
    <div class="search-controls">
      <el-input
        v-model="qaQuestion"
        placeholder="Ask one question against the active workspace"
        clearable
      />
      <el-button type="primary" :loading="isAskingQuestion" @click="askDashboardQuestion">
        Ask
      </el-button>
    </div>
  </div>

  <article v-if="qaResult" class="qa-result-card">
    <p class="qa-result-status" :data-grounded="qaResult.grounded">
      {{ qaResult.grounded ? 'Grounded answer' : 'Insufficient evidence' }}
    </p>
    <pre class="excerpt">{{ qaResult.answer }}</pre>
    <div v-if="qaResult.citations.length" class="citation-list">
      <article v-for="citation in qaResult.citations" :key="citation.chunk_id" class="citation-card">
        <strong>{{ citation.filename }}</strong>
        <p class="search-location">
          {{ citation.section_heading || 'Unsectioned excerpt' }}
          <span>·</span>
          {{ citation.storage_path }}
        </p>
        <pre class="excerpt">{{ citation.excerpt }}</pre>
      </article>
    </div>
  </article>
  <p v-else class="section-hint">Ask one question to get a grounded answer from indexed documents.</p>
</section>
```

```ts
import {
  api,
  askWorkspaceQuestion as requestWorkspaceQuestion,
  type DocumentDetail,
  type DocumentSummary,
  type QAAskResponse,
  type SearchResultItem,
  type UploadDocumentsResponse,
  type UploadSummary,
  type Workspace,
} from '../api'

const qaQuestion = ref('')
const isAskingQuestion = ref(false)
const qaResult = ref<QAAskResponse | null>(null)
const qaErrorMessage = ref('')

async function askDashboardQuestion() {
  if (!selectedWorkspaceId.value) return

  const question = qaQuestion.value.trim()
  qaErrorMessage.value = ''
  if (!question) {
    qaResult.value = null
    return
  }

  isAskingQuestion.value = true
  try {
    qaResult.value = await requestWorkspaceQuestion(
      selectedWorkspaceId.value,
      {
        question,
        mode: searchMode.value,
      },
      session.accessToken,
    )
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, 'Unable to ask the workspace question right now.')
  } finally {
    isAskingQuestion.value = false
  }
}
```

```ts
defineExpose({
  askDashboardQuestion,
  qaErrorMessage,
  qaQuestion,
  qaResult,
  // keep the existing exposed fields below this line
})
```

```css
.qa-shell {
  margin-bottom: 20px;
  border-radius: 28px;
  padding: 24px;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(148, 163, 184, 0.18);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.08);
}

.qa-shell__header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.qa-result-card,
.citation-card {
  border-radius: 22px;
  border: 1px solid #e2e8f0;
  background: linear-gradient(180deg, #ffffff, #f8fafc);
}

.qa-result-card {
  padding: 20px;
}

.citation-list {
  display: grid;
  gap: 12px;
  margin-top: 16px;
}

.citation-card {
  padding: 16px;
}

.qa-result-status {
  margin: 0 0 12px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #0f766e;
}
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: add dashboard qa answer panel"
```

### Task 2: Add Refusal Rendering, Current-Document Scope, and Citation Navigation

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
test('renders refusal answers and preserves citations returned by the backend', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createQAResponse({
      answer: 'The available evidence is not sufficient to answer this question.',
      grounded: false,
      reason: 'insufficient_evidence',
    }),
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What does the document say about spaced repetition?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect((wrapper.vm as any).qaResult.grounded).toBe(false)
  expect(wrapper.text()).toContain('The available evidence is not sufficient to answer this question.')
  expect(wrapper.text()).toContain('notes.md')
})

test('sends document_id when current-document QA scope is enabled', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createQAResponse(),
  })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  ;(wrapper.vm as any).limitQaToCurrentDocument = true
  ;(wrapper.vm as any).qaQuestion = 'What does the current document say about retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/qa/ask',
    {
      question: 'What does the current document say about retrieval practice?',
      mode: 'hybrid',
      document_id: 9,
    },
    expect.any(Object),
  )
})

test('opens the cited document through the existing detail flow', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createQAResponse(),
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What does the document say about retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()
  await (wrapper.vm as any).openQaCitation(createQACitation())
  await flushPromises()

  expect((wrapper.vm as any).isDetailOpen).toBe(true)
  expect((wrapper.vm as any).documentDetail.filename).toBe('notes.md')
  expect((wrapper.vm as any).activeSearchResult.section_heading).toBe('Chapter 4')
})
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: FAIL because the QA panel does not yet support refusal-specific status, current-document scoping, or citation navigation.

- [ ] **Step 3: Write the minimal implementation**

```vue
<el-button
  :disabled="!documentDetail"
  :type="limitQaToCurrentDocument ? 'primary' : 'default'"
  @click="toggleQaScope"
>
  Current document
</el-button>
```

```vue
<button
  v-for="citation in qaResult.citations"
  :key="citation.chunk_id"
  class="citation-card"
  type="button"
  @click="openQaCitation(citation)"
>
  <strong>{{ citation.filename }}</strong>
  <p class="search-location">
    {{ citation.section_heading || 'Unsectioned excerpt' }}
    <span>·</span>
    {{ citation.storage_path }}
  </p>
  <pre class="excerpt">{{ citation.excerpt }}</pre>
</button>
```

```ts
import type { QACitation } from '../api'

const limitQaToCurrentDocument = ref(false)

function toggleQaScope() {
  if (!documentDetail.value) return
  limitQaToCurrentDocument.value = !limitQaToCurrentDocument.value
}

function buildQaCitationResult(citation: QACitation): SearchResultItem {
  return {
    chunk_id: citation.chunk_id,
    document_id: citation.document_id,
    workspace_id: citation.workspace_id,
    text: citation.excerpt,
    score: citation.score,
    metadata: citation.metadata,
    filename: citation.filename,
    storage_path: citation.storage_path,
    section_heading: citation.section_heading,
    section_index: citation.section_index,
  }
}

async function openQaCitation(citation: QACitation) {
  activeSearchResult.value = buildQaCitationResult(citation)
  await loadDocumentDetail(citation.document_id, { open: true })
}

async function askDashboardQuestion() {
  if (!selectedWorkspaceId.value) return

  const question = qaQuestion.value.trim()
  qaErrorMessage.value = ''
  if (!question) {
    qaResult.value = null
    return
  }

  isAskingQuestion.value = true
  try {
    qaResult.value = await requestWorkspaceQuestion(
      selectedWorkspaceId.value,
      {
        question,
        mode: searchMode.value,
        ...(limitQaToCurrentDocument.value && documentDetail.value
          ? { document_id: documentDetail.value.id }
          : {}),
      },
      session.accessToken,
    )
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, 'Unable to ask the workspace question right now.')
  } finally {
    isAskingQuestion.value = false
  }
}
```

```css
.citation-card {
  width: 100%;
  text-align: left;
  cursor: pointer;
}

.qa-result-status[data-grounded='false'] {
  color: #b45309;
}
```

```ts
defineExpose({
  limitQaToCurrentDocument,
  openQaCitation,
  toggleQaScope,
  // keep the existing exposed fields below this line
})
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: add dashboard qa citation tracing"
```

### Task 3: Add Request-Failure Messaging and QA State Reset Rules

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
test('shows the latest QA request error when the ask request fails', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
  mockedApi.post.mockRejectedValueOnce({
    response: {
      data: {
        detail: 'QA backend unavailable',
      },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What does the document say about retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect((wrapper.vm as any).qaErrorMessage).toBe('QA backend unavailable')
  expect(wrapper.text()).toContain('QA backend unavailable')
})

test('clears QA state after switching workspace', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace(), createSecondWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary({
            id: 21,
            workspace_id: 2,
            filename: 'guide.pdf',
            file_extension: 'pdf',
            storage_path: 'workspaces/2/documents/21/original/guide.pdf',
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What does the document say about retrieval practice?'
  ;(wrapper.vm as any).qaResult = createQAResponse()
  ;(wrapper.vm as any).qaErrorMessage = 'Old QA error'
  ;(wrapper.vm as any).limitQaToCurrentDocument = true

  const workspaceSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
  workspaceSelect.vm.$emit('update:modelValue', 2)
  workspaceSelect.vm.$emit('change', 2)
  await flushPromises()

  expect((wrapper.vm as any).qaQuestion).toBe('')
  expect((wrapper.vm as any).qaResult).toBeNull()
  expect((wrapper.vm as any).qaErrorMessage).toBe('')
  expect((wrapper.vm as any).limitQaToCurrentDocument).toBe(false)
})

test('turns off current-document QA scope when the detail drawer closes', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  ;(wrapper.vm as any).limitQaToCurrentDocument = true
  ;(wrapper.vm as any).isDetailOpen = false
  await flushPromises()

  expect((wrapper.vm as any).limitQaToCurrentDocument).toBe(false)
})
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: FAIL because the QA error message area and reset rules are not fully wired yet.

- [ ] **Step 3: Write the minimal implementation**

```vue
<p v-if="qaErrorMessage" class="section-hint error-hint">{{ qaErrorMessage }}</p>
```

```ts
function clearQaState({ clearQuestion = true }: { clearQuestion?: boolean } = {}) {
  if (clearQuestion) {
    qaQuestion.value = ''
  }
  qaResult.value = null
  qaErrorMessage.value = ''
  limitQaToCurrentDocument.value = false
}
```

```ts
async function handleWorkspaceChange(workspaceId: number | null) {
  session.currentWorkspace = workspaces.value.find((item) => item.id === workspaceId) ?? null
  clearStatusPolling()
  activeSearchResult.value = null
  documentDetail.value = null
  filenameDraft.value = ''
  tagDraft.value = ''
  lastUploadSummary.value = null
  uploadErrorMessage.value = ''
  searchKeyword.value = ''
  documentTagFilter.value = ''
  documentExtensionFilter.value = ''
  statusFilter.value = 'all'
  knowledgeQuery.value = ''
  searchResults.value = []
  knowledgeTagFilter.value = ''
  knowledgeExtensionFilter.value = ''
  limitKnowledgeSearchToCurrentDocument.value = false
  clearQaState()
  isDetailOpen.value = false
  await loadDocuments()
}
```

```ts
watch(isDetailOpen, (open) => {
  if (open) {
    syncStatusPolling()
    return
  }
  activeSearchResult.value = null
  documentDetail.value = null
  filenameDraft.value = ''
  tagDraft.value = ''
  limitKnowledgeSearchToCurrentDocument.value = false
  limitQaToCurrentDocument.value = false
  syncStatusPolling()
})
```

```ts
async function deleteDocument() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return

  const documentId = documentDetail.value.id
  isDeletingDocument.value = true
  try {
    await api.delete(`/workspaces/${selectedWorkspaceId.value}/documents/${documentId}`, {
      headers: authHeader(),
    })
    documents.value = documents.value.filter((document) => document.id !== documentId)
    searchResults.value = searchResults.value.filter((result) => result.document_id !== documentId)
    if (activeSearchResult.value?.document_id === documentId) {
      activeSearchResult.value = null
    }
    if (limitQaToCurrentDocument.value) {
      limitQaToCurrentDocument.value = false
    }
    documentDetail.value = null
    filenameDraft.value = ''
    tagDraft.value = ''
    isDetailOpen.value = false
  } finally {
    isDeletingDocument.value = false
    syncStatusPolling()
  }
}
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "fix: reset dashboard qa state cleanly"
```

### Task 4: Verify the Frontend QA Regression Surface

**Files:**
- Modify: `frontend/src/views/DashboardView.vue` (only if a regression fix is required)
- Modify: `frontend/src/api.ts` (only if a regression fix is required)
- Modify: `frontend/tests/dashboard-view.spec.ts` (only if a regression fix is required)

- [ ] **Step 1: Run the focused dashboard suite**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 2: Run the full frontend suite**

Run: `npm test`

Expected: PASS

- [ ] **Step 3: Run the backend QA API contract suite**

Run: `python -m pytest backend/tests/test_qa_api.py -q`

Expected: PASS

- [ ] **Step 4: If verification fails, return to the relevant earlier task instead of expanding scope**

If any command in Steps 1-3 fails:

- return to Task 1 if the failure is about the QA request payload, missing answer rendering, or API typing
- return to Task 2 if the failure is about refusal rendering, document scoping, or citation navigation
- return to Task 3 if the failure is about reset behavior or request-failure messaging
- do not add chat history, summary entry points, new stores, new routes, or new MCP tools during regression cleanup

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "test: verify dashboard qa panel regression surface"
```

Only create this final commit if Task 4 required a small regression fix after the main feature commits. If all verification passes immediately after Tasks 1-3, skip this commit.
