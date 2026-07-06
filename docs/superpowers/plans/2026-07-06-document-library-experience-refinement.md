# Document Library Experience Refinement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refine the current document library so failed-state feedback, document/detail refresh behavior, and search-source tracing stay consistent without expanding the backend API surface.

**Architecture:** Keep this round frontend-first and scoped to the existing dashboard view. Reuse current `DocumentSummary`, `DocumentDetail`, and `SearchResultItem` fields from the existing API, add minimal derived UI state inside `DashboardView.vue`, and lock the behavior down with targeted Vitest coverage before changing implementation.

**Tech Stack:** Vue 3, TypeScript, Vitest, Vue Test Utils

---

## File Structure

- `frontend/src/views/DashboardView.vue`
  Responsibility: owns document-library UI behavior, including list rendering, detail drawer state, search-source context, and section-chip display.
- `frontend/tests/dashboard-view.spec.ts`
  Responsibility: regression coverage for document-library experience behaviors, including upload refresh, failure states, search-source display, and detail synchronization.

### Task 1: Surface Failed Document Summaries from Existing Metadata

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
test('shows failed document summary in the document list and detail drawer', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary({
            filename: 'scan.png',
            file_extension: 'png',
            status: 'failed',
            metadata: { ocr_used: true, ocr_error: 'ocr failed on page 1' },
          }),
        ],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({
          filename: 'scan.png',
          file_extension: 'png',
          status: 'failed',
          metadata: { ocr_used: true, ocr_error: 'ocr failed on page 1' },
        }),
        document_kind: 'image',
        ocr_required: true,
        preview_excerpt: '',
        preview_sections: [],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  expect(wrapper.text()).toContain('ocr failed on page 1')

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  expect(wrapper.text()).toContain('ocr failed on page 1')
})

test('polling a failed document refresh keeps the latest failure summary aligned', async () => {
  vi.useFakeTimers()
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'processing', metadata: {} })],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({ status: 'processing', metadata: {} }),
        document_kind: 'image',
        ocr_required: true,
        preview_excerpt: '',
        preview_sections: [],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary({
            status: 'failed',
            metadata: { ocr_used: true, ocr_error: 'ocr failed after retry' },
          }),
        ],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({
          status: 'failed',
          metadata: { ocr_used: true, ocr_error: 'ocr failed after retry' },
        }),
        document_kind: 'image',
        ocr_required: true,
        preview_excerpt: '',
        preview_sections: [],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  await vi.advanceTimersByTimeAsync(2000)
  await flushPromises()

  expect((wrapper.vm as any).documents[0].status).toBe('failed')
  expect((wrapper.vm as any).documentDetail.status).toBe('failed')
  expect(wrapper.text()).toContain('ocr failed after retry')

  wrapper.unmount()
})
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `npx vitest run tests/dashboard-view.spec.ts`

Expected: FAIL because the current document card template does not render the failure summary from `metadata.ocr_error`.

- [ ] **Step 3: Write the minimal implementation**

```vue
<p
  v-if="document.status === 'failed'"
  class="panel-hint error-hint document-card__failure"
>
  {{ getDocumentFailureMessage(document) }}
</p>
```

```ts
type FailureMetadataCarrier = {
  status: string
  metadata: Record<string, unknown>
}

function getDocumentFailureMessage(document: FailureMetadataCarrier | null | undefined) {
  if (!document || document.status !== 'failed') {
    return ''
  }
  const candidate = document.metadata?.ocr_error
  if (typeof candidate === 'string' && candidate.trim()) {
    return candidate
  }
  return '处理失败，请打开详情查看原因。'
}

const ocrErrorMessage = computed(() => getDocumentFailureMessage(documentDetail.value))
```

```css
.document-card__failure {
  margin-top: 12px;
}
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `npx vitest run tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: surface failed document summaries in dashboard"
```

### Task 2: Highlight the Matched Preview Section and Clear It When Source Context Goes Stale

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
test('highlights the matched preview section when opening a search result', async () => {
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
        items: [createSearchItem()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 3', 'Chapter 4'],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await wrapper.find('.search-result-card').trigger('click')
  await flushPromises()

  const highlightedSection = wrapper.find('.section-chip--active')
  expect(highlightedSection.exists()).toBe(true)
  expect(highlightedSection.text()).toBe('Chapter 4')
})

test('clears the matched preview section highlight when the active source becomes stale', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'completed' })],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createSearchItem()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({ status: 'completed' }),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary({
            status: 'failed',
            metadata: { ocr_used: true, ocr_error: 'ocr failed after refresh' },
          }),
        ],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({
          status: 'failed',
          metadata: { ocr_used: true, ocr_error: 'ocr failed after refresh' },
        }),
        document_kind: 'image',
        ocr_required: true,
        preview_excerpt: '',
        preview_sections: ['Chapter 4'],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await wrapper.find('.search-result-card').trigger('click')
  await flushPromises()

  expect(wrapper.find('.section-chip--active').exists()).toBe(true)

  await (wrapper.vm as any).refreshDocuments()
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.status).toBe('failed')
  expect((wrapper.vm as any).activeSearchResult).toBeNull()
  expect(wrapper.find('.section-chip--active').exists()).toBe(false)
})
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `npx vitest run tests/dashboard-view.spec.ts`

Expected: FAIL because the current section chips have no active-state class and no derived matched section state.

- [ ] **Step 3: Write the minimal implementation**

```vue
<span
  v-for="section in documentDetail.preview_sections"
  :key="section"
  class="section-chip"
  :class="{ 'section-chip--active': activePreviewSection === section }"
>
  {{ section }}
</span>
```

```ts
const activePreviewSection = computed(() => {
  if (!documentDetail.value || documentDetail.value.status !== 'completed') {
    return ''
  }
  const activeSectionHeading = activeSearchResult.value?.section_heading?.trim() ?? ''
  if (!activeSectionHeading) {
    return ''
  }
  return (
    documentDetail.value.preview_sections.find((section) => section === activeSectionHeading) ?? ''
  )
})
```

```css
.section-chip--active {
  background: #0f766e;
  color: #ecfeff;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.22);
}
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `npx vitest run tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: highlight traced preview sections"
```

### Task 3: Verify the Dashboard Experience Regression Surface

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts` (only if small expectation updates are still needed after Tasks 1-2)
- Modify: `frontend/src/views/DashboardView.vue` (only if a regression fix is required)

- [ ] **Step 1: Run the focused dashboard suite**

Run: `npx vitest run tests/dashboard-view.spec.ts`

Expected: PASS, including the new failure-summary and preview-section-highlight scenarios.

- [ ] **Step 2: Run the frontend test suite**

Run: `npm test`

Expected: PASS

- [ ] **Step 3: Run the backend regression suite to confirm no API contract break**

Run: `python -m pytest backend/tests/test_documents_api.py backend/tests/test_document_detail_api.py backend/tests/test_search_api.py -q`

Expected: PASS

- [ ] **Step 4: If verification fails, return to the relevant earlier task instead of inventing new scope here**

If any command in Steps 1-3 fails:

- return to Task 1 if the failure is about failed-state summaries or detail/list alignment
- return to Task 2 if the failure is about preview section highlighting or active source cleanup
- do not add backend fields, new endpoints, or broader UI changes during verification cleanup

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "test: verify document library experience refinements"
```

Only create this final commit if Task 3 needed an extra code or test adjustment after the main feature commits. If all verification passes immediately after Tasks 1-2, skip this commit.
