import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import DashboardView from '../src/views/DashboardView.vue'
import { api } from '../src/api'
import { useSessionStore } from '../src/stores/session'

vi.mock('../src/api', () => {
  const mockedApi = {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  }

  return {
    api: mockedApi,
    askWorkspaceQuestion: vi.fn(
      async (workspaceId: number, payload: unknown, accessToken: string) => {
        const requestPath = `/workspaces/${workspaceId}/qa/ask`
        const requestConfig = {
          headers: {
            Authorization: `Bearer ${accessToken}`,
          },
        }
        const response = await mockedApi.post(requestPath, payload, requestConfig)
        return response.data
      },
    ),
    createConversation: vi.fn(async (workspaceId: number, accessToken: string) => {
      const response = await mockedApi.post(
        `/workspaces/${workspaceId}/conversations`,
        {},
        {
          headers: {
            Authorization: `Bearer ${accessToken}`,
          },
        },
      )
      return response.data
    }),
    listConversations: vi.fn(async (workspaceId: number, accessToken: string) => {
      const response = await mockedApi.get(`/workspaces/${workspaceId}/conversations`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      return response.data
    }),
    renameConversation: vi.fn(
      async (workspaceId: number, conversationId: number, title: string, accessToken: string) => {
        const response = await mockedApi.patch(
          `/workspaces/${workspaceId}/conversations/${conversationId}`,
          { title },
          { headers: { Authorization: `Bearer ${accessToken}` } },
        )
        return response.data
      },
    ),
    removeConversation: vi.fn(async (workspaceId: number, conversationId: number, accessToken: string) => {
      await mockedApi.delete(`/workspaces/${workspaceId}/conversations/${conversationId}`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
    }),
    getPreferences: vi.fn(async (accessToken: string) => {
      const response = await mockedApi.get('/preferences', {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      return response.data
    }),
    updatePreferences: vi.fn(async (payload: unknown, accessToken: string) => {
      const response = await mockedApi.patch('/preferences', payload, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      return response.data
    }),
    exportConversation: vi.fn(async (workspaceId: number, conversationId: number, accessToken: string) => {
      const response = await mockedApi.get(
        `/workspaces/${workspaceId}/conversations/${conversationId}/export`,
        { headers: { Authorization: `Bearer ${accessToken}` }, responseType: 'text' },
      )
      return response.data
    }),
    exportDocumentSummary: vi.fn(async (workspaceId: number, documentId: number, accessToken: string) => {
      const response = await mockedApi.get(
        `/workspaces/${workspaceId}/documents/${documentId}/summary/export`,
        { headers: { Authorization: `Bearer ${accessToken}` }, responseType: 'text' },
      )
      return response.data
    }),
    summarizeDocument: vi.fn(async (workspaceId: number, documentId: number, accessToken: string) => {
      const response = await mockedApi.post(
        `/workspaces/${workspaceId}/documents/${documentId}/summary`,
        undefined,
        {
          headers: {
            Authorization: `Bearer ${accessToken}`,
          },
        },
      )
      return response.data
    }),
  }
})

const mockedApi = vi.mocked(api, true)
let pinia: ReturnType<typeof createPinia>

function createWorkspace() {
  return { id: 1, name: '默认工作区', owner_user_id: 1 }
}

function createSecondWorkspace() {
  return { id: 2, name: 'Workspace 2', owner_user_id: 1 }
}

function createDocumentSummary(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    id: 9,
    workspace_id: 1,
    owner_user_id: 1,
    filename: 'notes.md',
    file_extension: 'md',
    file_hash: 'abc',
    storage_path: 'workspaces/1/documents/9/original/notes.md',
    mime_type: 'text/markdown',
    page_count: 0,
    file_size: 20,
    status: 'completed',
    tags: ['study'],
    metadata: {},
    created_at: '2026-07-01T00:00:00Z',
    updated_at: '2026-07-01T00:00:00Z',
    ...overrides,
  }
}

function createSearchItem(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    chunk_id: '9:0',
    document_id: 9,
    workspace_id: 1,
    text: 'Retrieval practice is a strong study method.',
    score: 0.88,
    metadata: {
      document_path: 'workspaces/1/documents/9/original/notes.md',
    },
    filename: 'notes.md',
    storage_path: 'workspaces/1/documents/9/original/notes.md',
    section_heading: 'Chapter 4',
    section_index: 0,
    ...overrides,
  }
}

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
    conversation_id: 33,
    ...overrides,
  }
}

function createConversationResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    id: 33,
    workspace_id: 1,
    owner_user_id: 1,
    title: 'Learning conversation',
    created_at: '2026-07-01T00:00:00Z',
    updated_at: '2026-07-01T00:00:00Z',
    turns: [],
    ...overrides,
  }
}

function createDocumentSummaryResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    document_id: 9,
    summary: 'Retrieval practice helps learners remember material by recalling it.',
    key_points: ['Retrieval practice strengthens memory.'],
    section_summaries: [
      {
        heading: 'Chapter 4',
        summary: 'Retrieval practice strengthens memory.',
        citations: [createQACitation()],
      },
    ],
    keywords: [{ text: 'retrieval practice', citations: [createQACitation()] }],
    review_outline: [{ text: 'Review Chapter 4', citations: [createQACitation()] }],
    study_questions: [
      {
        question: 'What strengthens memory?',
        answer: 'Retrieval practice.',
        citations: [createQACitation()],
      },
    ],
    grounded: true,
    reason: null,
    citations: [createQACitation()],
    ...overrides,
  }
}

function mountDashboard() {
  return mount(DashboardView, {
    global: {
      plugins: [pinia],
      stubs: {
        'el-select': {
          name: 'ElSelect',
          props: ['modelValue'],
          emits: ['update:modelValue', 'change'],
          template: '<div><slot /></div>',
        },
        'el-option': {
          props: ['label', 'value'],
          template: '<div />',
        },
        'el-upload': { template: '<div><slot /></div>' },
        'el-button': {
          props: ['type', 'disabled', 'loading'],
          template:
            '<button v-bind="$attrs" :data-type="type" :disabled="disabled"><slot /></button>',
        },
        'el-dialog': {
          props: ['modelValue', 'title'],
          template:
            '<div v-if="modelValue"><h2>{{ title }}</h2><slot /><slot name="footer" /></div>',
        },
        'el-drawer': { template: '<div><slot /><slot name="footer" /></div>' },
        'el-tag': { template: '<span><slot /></span>' },
        'el-input': {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        'el-empty': { template: '<div><slot /></div>' },
        'el-space': { template: '<div><slot /></div>' },
        'el-skeleton': { template: '<div><slot /></div>' },
      },
    },
  })
}

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  const session = useSessionStore()
  session.accessToken = 'token'
  session.currentWorkspace = createWorkspace()
  mockedApi.get.mockReset()
  mockedApi.post.mockReset()
  mockedApi.patch.mockReset()
  mockedApi.delete.mockReset()
})

afterEach(() => {
  vi.useRealTimers()
})

test('renders defense-friendly Chinese QA controls', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: { items: [] },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  expect(wrapper.text()).toContain('知识问答')
  expect(wrapper.text()).toContain('可信回答')
  expect(wrapper.text()).toContain('当前文档')
  expect(wrapper.text()).toContain('新建对话')
  expect(wrapper.text()).toContain('提问')
  expect(wrapper.text()).not.toContain('Grounded Answer')
})

test('renders workspace actions and primary preference load button', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })

  const wrapper = mountDashboard()
  await flushPromises()

  expect(wrapper.find('[data-testid="create-workspace"]').exists()).toBe(true)
  expect(wrapper.find('[data-testid="rename-workspace"]').exists()).toBe(true)
  expect(wrapper.find('[data-testid="delete-workspace"]').exists()).toBe(true)
  expect(wrapper.find('[data-testid="load-preferences"]').attributes('data-type')).toBe('primary')
})

test('creates a workspace and switches to it', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.post.mockResolvedValueOnce({ data: createSecondWorkspace() })

  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).openCreateWorkspaceDialog()
  ;(wrapper.vm as any).workspaceNameDraft = 'Workspace 2'

  await (wrapper.vm as any).submitWorkspace()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces',
    { name: 'Workspace 2' },
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).selectedWorkspaceId).toBe(2)
  expect((wrapper.vm as any).workspaces).toEqual([createWorkspace(), createSecondWorkspace()])
  expect(useSessionStore().currentWorkspace?.id).toBe(2)
})

test('renames the current workspace in the list and session', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.patch.mockResolvedValueOnce({
    data: { ...createWorkspace(), name: '课程资料' },
  })

  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).openRenameWorkspaceDialog()
  ;(wrapper.vm as any).workspaceNameDraft = '课程资料'

  await (wrapper.vm as any).submitWorkspace()
  await flushPromises()

  expect(mockedApi.patch).toHaveBeenCalledWith(
    '/workspaces/1',
    { name: '课程资料' },
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).workspaces[0].name).toBe('课程资料')
  expect(useSessionStore().currentWorkspace?.name).toBe('课程资料')
})

test('deletes an empty workspace and preserves state when deletion is rejected', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace(), createSecondWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [] } })
    .mockResolvedValueOnce({ data: { items: [] } })
  mockedApi.delete.mockResolvedValueOnce({})

  const wrapper = mountDashboard()
  await flushPromises()
  ;(wrapper.vm as any).selectedWorkspaceId = 2
  useSessionStore().currentWorkspace = createSecondWorkspace()

  await (wrapper.vm as any).deleteCurrentWorkspace()
  await flushPromises()

  expect(mockedApi.delete).toHaveBeenCalledWith(
    '/workspaces/2',
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).selectedWorkspaceId).toBe(1)
  expect(useSessionStore().currentWorkspace?.id).toBe(1)

  mockedApi.delete.mockRejectedValueOnce({
    response: { data: { detail: 'Workspace is not empty' } },
  })
  ;(wrapper.vm as any).searchKeyword = 'keep-me'

  await (wrapper.vm as any).deleteCurrentWorkspace()

  expect((wrapper.vm as any).searchKeyword).toBe('keep-me')
  expect((wrapper.vm as any).selectedWorkspaceId).toBe(1)
  expect((wrapper.vm as any).workspaceErrorMessage).toBe('Workspace is not empty')
})

test('loads document detail and saves tags', async () => {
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
        preview_excerpt: '# Chapter 1\nOverview',
        preview_sections: ['Chapter 1'],
      },
    })
  mockedApi.patch.mockResolvedValueOnce({
    data: {
      ...createDocumentSummary(),
      tags: ['study', 'chapter-1'],
      document_kind: 'text',
      ocr_required: false,
      preview_excerpt: '# Chapter 1\nOverview',
      preview_sections: ['Chapter 1'],
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  expect(wrapper.text()).toContain('Chapter 1')
  expect(wrapper.text()).toContain('notes.md')

  ;(wrapper.vm as any).tagDraft = 'study, chapter-1'
  await (wrapper.vm as any).saveTags()
  await flushPromises()

  expect(mockedApi.patch).toHaveBeenCalledWith(
    '/workspaces/1/documents/9',
    { tags: ['study', 'chapter-1'] },
    expect.any(Object),
  )
  expect((wrapper.vm as any).documentDetail.tags).toEqual(['study', 'chapter-1'])
})

test('uploads a document and refreshes document list', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: { items: [] },
    })
    .mockResolvedValueOnce({
      data: { items: [createDocumentSummary()] },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      documents: [createDocumentSummary()],
      summary: { created: 1, duplicate: 0, refreshed: 0 },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  const file = new File(['hello'], 'notes.md', { type: 'text/markdown' })
  await (wrapper.vm as any).uploadDocuments({ file })
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/upload',
    expect.any(FormData),
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
        'Content-Type': 'multipart/form-data',
      }),
    }),
  )
  expect((wrapper.vm as any).documents).toHaveLength(1)
  expect((wrapper.vm as any).documents[0].filename).toBe('notes.md')
  expect((wrapper.vm as any).lastUploadSummary).toEqual({
    created: 1,
    duplicate: 0,
    refreshed: 0,
  })
})

test('refreshes open document detail after upload updates an existing document', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: { items: [createDocumentSummary()] },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 1\nOld preview text',
        preview_sections: ['Chapter 1'],
      },
    })
    .mockResolvedValueOnce({
      data: { items: [createDocumentSummary({ status: 'completed' })] },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({ status: 'completed' }),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 1\nUpdated preview text',
        preview_sections: ['Chapter 1'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      documents: [
        {
          ...createDocumentSummary({ status: 'pending' }),
          document_kind: 'text',
          ocr_required: false,
          preview_excerpt: '# Chapter 1\nUpdated preview text',
          preview_sections: ['Chapter 1'],
        },
      ],
      summary: { created: 0, duplicate: 0, refreshed: 1 },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.preview_excerpt).toBe('# Chapter 1\nOld preview text')

  const file = new File(['updated'], 'notes.md', { type: 'text/markdown' })
  await (wrapper.vm as any).uploadDocuments({ file })
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.preview_excerpt).toBe('# Chapter 1\nUpdated preview text')
  expect((wrapper.vm as any).lastUploadSummary).toEqual({
    created: 0,
    duplicate: 0,
    refreshed: 1,
  })
})

test('classifies duplicate upload results for the latest import summary', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: { items: [createDocumentSummary()] },
    })
    .mockResolvedValueOnce({
      data: { items: [createDocumentSummary()] },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      documents: [createDocumentSummary()],
      summary: { created: 0, duplicate: 1, refreshed: 0 },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  const file = new File(['duplicate'], 'copy.txt', { type: 'text/plain' })
  await (wrapper.vm as any).uploadDocuments({ file })
  await flushPromises()

  expect((wrapper.vm as any).lastUploadSummary).toEqual({
    created: 0,
    duplicate: 1,
    refreshed: 0,
  })
})

test('shows the latest upload error when import fails', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: { items: [] },
    })
  mockedApi.post.mockRejectedValueOnce({
    response: {
      data: {
        detail: 'Workspace not found',
      },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  const file = new File(['hello'], 'notes.md', { type: 'text/markdown' })
  await expect((wrapper.vm as any).uploadDocuments({ file })).resolves.toBeUndefined()
  await flushPromises()

  expect((wrapper.vm as any).uploadErrorMessage).toBe('Workspace not found')
  expect(wrapper.text()).toContain('Workspace not found')
})

test('shows failure metadata for failed OCR document detail', async () => {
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
            metadata: { ocr_used: true, ocr_error: 'ocr failed' },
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
          metadata: { ocr_used: true, ocr_error: 'ocr failed' },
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

  expect(wrapper.text()).toContain('ocr failed')
})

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
  expect(wrapper.text()).toContain('重试入库')
})

test('polls document list while there are pending documents', async () => {
  vi.useFakeTimers()
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'pending' })],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'completed' })],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  expect((wrapper.vm as any).documents[0].status).toBe('pending')

  await vi.advanceTimersByTimeAsync(2000)
  await flushPromises()

  expect((wrapper.vm as any).documents[0].status).toBe('completed')

  wrapper.unmount()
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

test('polls open document detail until processing completes', async () => {
  vi.useFakeTimers()
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'pending' })],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({ status: 'pending' }),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '',
        preview_sections: [],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary({ status: 'completed' })],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary({ status: 'completed' }),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: 'Updated preview text',
        preview_sections: ['Chapter 1'],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.status).toBe('pending')

  await vi.advanceTimersByTimeAsync(2000)
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.status).toBe('completed')
  expect((wrapper.vm as any).documentDetail.preview_excerpt).toBe('Updated preview text')

  wrapper.unmount()
})

test('refreshing documents clears stale search results for pending documents', async () => {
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
        items: [createDocumentSummary({ status: 'pending' })],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect((wrapper.vm as any).searchResults).toHaveLength(1)

  await (wrapper.vm as any).refreshDocuments()
  await flushPromises()

  expect((wrapper.vm as any).documents[0].status).toBe('pending')
  expect((wrapper.vm as any).searchResults).toEqual([])
})

test('refreshing documents closes stale detail when the document no longer exists', async () => {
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
        preview_excerpt: '# Chapter 1\nOverview',
        preview_sections: ['Chapter 1'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [],
      },
    })
    .mockRejectedValueOnce({
      response: {
        data: {
          detail: 'Document not found',
        },
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  await expect((wrapper.vm as any).refreshDocuments()).resolves.toBeUndefined()
  await flushPromises()

  expect((wrapper.vm as any).documents).toEqual([])
  expect((wrapper.vm as any).documentDetail).toBeNull()
  expect((wrapper.vm as any).isDetailOpen).toBe(false)
})

test('clears document list filters after switching workspace', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace(), createSecondWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary(),
          createDocumentSummary({
            id: 10,
            filename: 'scan.png',
            file_extension: 'png',
            status: 'failed',
            tags: ['ocr'],
          }),
        ],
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
            status: 'completed',
            tags: ['reference'],
            storage_path: 'workspaces/2/documents/21/original/guide.pdf',
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).searchKeyword = 'scan'
  ;(wrapper.vm as any).documentTagFilter = 'ocr'
  ;(wrapper.vm as any).documentExtensionFilter = 'png'
  ;(wrapper.vm as any).statusFilter = 'failed'
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(1)

  const workspaceSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
  workspaceSelect.vm.$emit('update:modelValue', 2)
  workspaceSelect.vm.$emit('change', 2)
  await flushPromises()

  expect((wrapper.vm as any).searchKeyword).toBe('')
  expect((wrapper.vm as any).documentTagFilter).toBe('')
  expect((wrapper.vm as any).documentExtensionFilter).toBe('')
  expect((wrapper.vm as any).statusFilter).toBe('all')
  expect((wrapper.vm as any).filteredDocuments).toHaveLength(1)
  expect((wrapper.vm as any).filteredDocuments[0].filename).toBe('guide.pdf')
})

test('switching workspace closes document detail and clears knowledge search query with results', async () => {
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
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createSearchItem()],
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
            status: 'completed',
            tags: ['reference'],
            storage_path: 'workspaces/2/documents/21/original/guide.pdf',
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect((wrapper.vm as any).isDetailOpen).toBe(true)
  expect((wrapper.vm as any).documentDetail?.id).toBe(9)
  expect((wrapper.vm as any).knowledgeQuery).toBe('retrieval')
  expect((wrapper.vm as any).searchResults).toHaveLength(1)

  const workspaceSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
  workspaceSelect.vm.$emit('update:modelValue', 2)
  workspaceSelect.vm.$emit('change', 2)
  await flushPromises()

  expect((wrapper.vm as any).isDetailOpen).toBe(false)
  expect((wrapper.vm as any).documentDetail).toBeNull()
  expect((wrapper.vm as any).knowledgeQuery).toBe('')
  expect((wrapper.vm as any).searchResults).toEqual([])
  expect((wrapper.vm as any).activeSearchResult).toBeNull()
})

test('clearing all document filters restores the full document list', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary(),
          createDocumentSummary({
            id: 10,
            filename: 'scan.png',
            file_extension: 'png',
            status: 'failed',
            tags: ['ocr'],
          }),
          createDocumentSummary({
            id: 11,
            filename: 'guide.pdf',
            file_extension: 'pdf',
            status: 'processing',
            tags: ['reference'],
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(3)

  ;(wrapper.vm as any).searchKeyword = 'scan'
  ;(wrapper.vm as any).documentTagFilter = 'ocr'
  ;(wrapper.vm as any).documentExtensionFilter = 'png'
  ;(wrapper.vm as any).statusFilter = 'failed'
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(1)
  expect((wrapper.vm as any).filteredDocuments[0].filename).toBe('scan.png')

  ;(wrapper.vm as any).searchKeyword = ''
  ;(wrapper.vm as any).documentTagFilter = ''
  ;(wrapper.vm as any).documentExtensionFilter = ''
  ;(wrapper.vm as any).statusFilter = 'all'
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(3)
  expect((wrapper.vm as any).filteredDocuments.map((document: any) => document.filename)).toEqual([
    'notes.md',
    'scan.png',
    'guide.pdf',
  ])
})

test('filters documents by keyword and status', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary(),
          createDocumentSummary({
            id: 10,
            filename: 'scan.png',
            file_extension: 'png',
            status: 'failed',
            tags: ['ocr'],
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).searchKeyword = 'scan'
  ;(wrapper.vm as any).statusFilter = 'failed'
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(1)
  expect((wrapper.vm as any).filteredDocuments[0].filename).toBe('scan.png')
})

test('filters documents by tag and extension', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary(),
          createDocumentSummary({
            id: 10,
            filename: 'scan.png',
            file_extension: 'png',
            tags: ['ocr', 'study'],
          }),
          createDocumentSummary({
            id: 11,
            filename: 'summary.txt',
            file_extension: 'txt',
            tags: ['ocr'],
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).documentTagFilter = 'ocr'
  ;(wrapper.vm as any).documentExtensionFilter = 'png'
  await flushPromises()

  expect((wrapper.vm as any).filteredDocuments).toHaveLength(1)
  expect((wrapper.vm as any).filteredDocuments[0].filename).toBe('scan.png')
})

test('deletes current document and closes detail drawer', async () => {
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
        preview_excerpt: '# Chapter 1\nOverview',
        preview_sections: ['Chapter 1'],
      },
    })
  mockedApi.delete.mockResolvedValueOnce({})

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  await (wrapper.vm as any).deleteDocument()
  await flushPromises()

  expect(mockedApi.delete).toHaveBeenCalledWith(
    '/workspaces/1/documents/9',
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).documents).toEqual([])
  expect((wrapper.vm as any).documentDetail).toBeNull()
  expect((wrapper.vm as any).isDetailOpen).toBe(false)
})

test('deletes current document and removes stale search context', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.delete.mockResolvedValueOnce({})

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await (wrapper.vm as any).openSearchResult(createSearchItem())
  await flushPromises()
  ;(wrapper.vm as any).limitKnowledgeSearchToCurrentDocument = true

  await (wrapper.vm as any).deleteDocument()
  await flushPromises()

  expect((wrapper.vm as any).documentDetail).toBeNull()
  expect((wrapper.vm as any).activeSearchResult).toBeNull()
  expect((wrapper.vm as any).searchResults).toEqual([])
  expect((wrapper.vm as any).limitKnowledgeSearchToCurrentDocument).toBe(false)
})

test('reindexes current document and updates status to pending', async () => {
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
        preview_excerpt: '# Chapter 1\nOverview',
        preview_sections: ['Chapter 1'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      ...createDocumentSummary({ status: 'pending' }),
      document_kind: 'text',
      ocr_required: false,
      preview_excerpt: '# Chapter 1\nOverview',
      preview_sections: ['Chapter 1'],
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  await (wrapper.vm as any).reindexDocument()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/reindex',
    undefined,
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).documentDetail.status).toBe('pending')
  expect((wrapper.vm as any).documents[0].status).toBe('pending')
})

test('reindexes current workspace and refreshes document statuses', async () => {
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
        items: [createDocumentSummary({ status: 'pending' })],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      status: 'pending',
      document_count: 1,
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).reindexWorkspace()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/reindex',
    undefined,
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).documents[0].status).toBe('pending')
})

test('renames current document and updates filename to pending result', async () => {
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
        preview_excerpt: '# Chapter 1\nOverview',
        preview_sections: ['Chapter 1'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      ...createDocumentSummary({
        filename: 'renamed-notes.md',
        storage_path: 'workspaces/1/documents/9/original/renamed-notes.md',
        status: 'pending',
      }),
      document_kind: 'text',
      ocr_required: false,
      preview_excerpt: '# Chapter 1\nOverview',
      preview_sections: ['Chapter 1'],
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  ;(wrapper.vm as any).filenameDraft = 'renamed-notes.md'
  await (wrapper.vm as any).renameDocument()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/rename',
    { filename: 'renamed-notes.md' },
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).documentDetail.filename).toBe('renamed-notes.md')
  expect((wrapper.vm as any).documents[0].filename).toBe('renamed-notes.md')
  expect((wrapper.vm as any).documents[0].status).toBe('pending')
})

test('renaming a document clears stale search source context while the document is pending', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: {
      ...createDocumentSummary({
        filename: 'renamed-notes.md',
        storage_path: 'workspaces/1/documents/9/original/renamed-notes.md',
        status: 'pending',
      }),
      document_kind: 'text',
      ocr_required: false,
      preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
      preview_sections: ['Chapter 4'],
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await (wrapper.vm as any).openSearchResult(createSearchItem())
  await flushPromises()

  ;(wrapper.vm as any).filenameDraft = 'renamed-notes.md'
  await (wrapper.vm as any).renameDocument()
  await flushPromises()

  expect((wrapper.vm as any).documentDetail.status).toBe('pending')
  expect((wrapper.vm as any).activeSearchResult).toBeNull()
  expect((wrapper.vm as any).searchResults).toEqual([])
})

test('searches workspace and shows source location details', async () => {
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

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect(mockedApi.get).toHaveBeenLastCalledWith(
    '/workspaces/1/search',
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
      params: expect.objectContaining({
        q: 'retrieval',
        mode: 'hybrid',
      }),
    }),
  )
  expect((wrapper.vm as any).searchResults).toHaveLength(1)
  expect((wrapper.vm as any).searchResults[0].section_heading).toBe('Chapter 4')
})

test('shows source context in document detail after opening a search result', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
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

  expect(wrapper.text()).toContain('命中来源')
  expect(wrapper.text()).toContain('Chapter 4')
  expect(wrapper.text()).toContain('workspaces/1/documents/9/original/notes.md')
})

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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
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

test('clears active source context when a new search returns no results', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await wrapper.find('.search-result-card').trigger('click')
  await flushPromises()

  expect((wrapper.vm as any).activeSearchResult).not.toBeNull()

  ;(wrapper.vm as any).knowledgeQuery = 'no-hit-query'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect((wrapper.vm as any).searchResults).toEqual([])
  expect((wrapper.vm as any).activeSearchResult).toBeNull()
})

test('refreshes active source context when a new search returns the same chunk with updated data', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval practice is a strong study method.',
        preview_sections: ['Chapter 4'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createSearchItem({
            filename: 'updated-notes.md',
            storage_path: 'workspaces/1/documents/9/original/updated-notes.md',
            score: 0.93,
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()
  await wrapper.find('.search-result-card').trigger('click')
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval refined'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect((wrapper.vm as any).searchResults[0].filename).toBe('updated-notes.md')
  expect((wrapper.vm as any).activeSearchResult.filename).toBe('updated-notes.md')
  expect((wrapper.vm as any).activeSearchResult.storage_path).toBe(
    'workspaces/1/documents/9/original/updated-notes.md',
  )
  expect((wrapper.vm as any).activeSearchResult.score).toBe(0.93)
})

test('searches workspace with tag and extension filters', async () => {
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

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  ;(wrapper.vm as any).knowledgeTagFilter = 'study, chapter-4'
  ;(wrapper.vm as any).knowledgeExtensionFilter = 'md'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect(mockedApi.get).toHaveBeenLastCalledWith(
    '/workspaces/1/search',
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
      params: expect.objectContaining({
        q: 'retrieval',
        mode: 'hybrid',
        file_extension: 'md',
        tags: ['study', 'chapter-4'],
      }),
    }),
  )
})

test('normalizes dotted extension filter for knowledge search', async () => {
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

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  ;(wrapper.vm as any).knowledgeExtensionFilter = '.md'
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect(mockedApi.get).toHaveBeenLastCalledWith(
    '/workspaces/1/search',
    expect.objectContaining({
      params: expect.objectContaining({
        q: 'retrieval',
        mode: 'hybrid',
        file_extension: 'md',
      }),
    }),
  )
})

test('searches current document when current document scope is enabled', async () => {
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
        preview_excerpt: '# Chapter 4\nRetrieval',
        preview_sections: ['Chapter 4'],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createSearchItem()],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()

  ;(wrapper.vm as any).knowledgeQuery = 'retrieval'
  ;(wrapper.vm as any).limitKnowledgeSearchToCurrentDocument = true
  await (wrapper.vm as any).runKnowledgeSearch()
  await flushPromises()

  expect(mockedApi.get).toHaveBeenLastCalledWith(
    '/workspaces/1/search',
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
      params: expect.objectContaining({
        q: 'retrieval',
        mode: 'hybrid',
        document_id: 9,
      }),
    }),
  )
})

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
  mockedApi.post
    .mockResolvedValueOnce({
      data: createConversationResponse(),
    })
    .mockResolvedValueOnce({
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
      conversation_id: 33,
    },
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).activeConversationId).toBe(33)
  expect((wrapper.vm as any).qaResult.answer).toBe('Retrieval practice strengthens long-term memory.')
  expect(wrapper.text()).toContain('Retrieval practice strengthens long-term memory.')
  expect(wrapper.text()).toContain('notes.md')
})

test('reuses the active conversation for follow-up questions', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
  mockedApi.post.mockImplementation(async (url: string, payload?: unknown) => {
    if (url === '/workspaces/1/conversations') {
      return { data: createConversationResponse() }
    }
    if (url === '/workspaces/1/qa/ask') {
      return { data: createQAResponse({ question: (payload as any).question }) }
    }
    throw new Error(`Unexpected POST ${url}`)
  })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).qaQuestion = 'What is retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  ;(wrapper.vm as any).qaQuestion = 'How should I review with it?'
  await (wrapper.vm as any).askDashboardQuestion()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/conversations',
    {},
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/qa/ask',
    expect.objectContaining({
      question: 'How should I review with it?',
      conversation_id: 33,
    }),
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).activeConversationId).toBe(33)
})

test('loads renames and deletes workspace conversations', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [createDocumentSummary()] } })

  const wrapper = mountDashboard()
  await flushPromises()

  mockedApi.get.mockResolvedValueOnce({
    data: [createConversationResponse({ id: 33, title: 'Review notes' })],
  })
  await (wrapper.vm as any).loadConversations()
  ;(wrapper.vm as any).selectConversation(33)
  ;(wrapper.vm as any).conversationTitleDraft = 'Exam review'
  mockedApi.patch.mockResolvedValueOnce({
    data: createConversationResponse({ id: 33, title: 'Exam review' }),
  })
  await (wrapper.vm as any).renameActiveConversation()
  mockedApi.delete.mockResolvedValueOnce({ data: null })
  await (wrapper.vm as any).deleteActiveConversation()
  await flushPromises()

  expect(mockedApi.get).toHaveBeenCalledWith(
    '/workspaces/1/conversations',
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect(mockedApi.patch).toHaveBeenCalledWith(
    '/workspaces/1/conversations/33',
    { title: 'Exam review' },
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect(mockedApi.delete).toHaveBeenCalledWith(
    '/workspaces/1/conversations/33',
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).conversations).toEqual([])
  expect((wrapper.vm as any).activeConversationId).toBeNull()
})

test('loads and saves preferences and exports markdown without model requests', async () => {
  mockedApi.get
    .mockResolvedValueOnce({ data: { items: [createWorkspace()] } })
    .mockResolvedValueOnce({ data: { items: [createDocumentSummary()] } })

  const wrapper = mountDashboard()
  await flushPromises()

  mockedApi.get.mockResolvedValueOnce({
    data: {
      default_search_mode: 'keyword',
      answer_language: 'en',
      default_qa_scope: 'current_document',
      updated_at: '2026-07-13T00:00:00Z',
    },
  })
  await (wrapper.vm as any).loadUserPreferences()
  mockedApi.patch.mockResolvedValueOnce({ data: {} })
  await (wrapper.vm as any).saveUserPreferences()

  ;(wrapper.vm as any).activeConversationId = 33
  ;(wrapper.vm as any).documentDetail = {
    ...createDocumentSummary(),
    document_kind: 'text',
    ocr_required: false,
    preview_excerpt: 'Preview',
    preview_sections: [],
  }
  mockedApi.get
    .mockResolvedValueOnce({ data: '# Conversation' })
    .mockResolvedValueOnce({ data: '# Summary' })
  await (wrapper.vm as any).exportActiveConversation()
  await (wrapper.vm as any).exportCurrentSummary()

  expect((wrapper.vm as any).searchMode).toBe('keyword')
  expect((wrapper.vm as any).answerLanguage).toBe('en')
  expect(mockedApi.patch).toHaveBeenCalledWith(
    '/preferences',
    expect.objectContaining({ answer_language: 'en' }),
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect(mockedApi.get).toHaveBeenCalledWith(
    '/workspaces/1/conversations/33/export',
    expect.objectContaining({ responseType: 'text' }),
  )
  expect(mockedApi.get).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/summary/export',
    expect.objectContaining({ responseType: 'text' }),
  )
  expect(mockedApi.post).not.toHaveBeenCalled()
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
  mockedApi.post
    .mockResolvedValueOnce({
      data: createConversationResponse(),
    })
    .mockResolvedValueOnce({
      data: createQAResponse({
        answer: '根据当前资料，没有找到足够依据回答这个问题。',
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
  expect(wrapper.text()).toContain('根据当前资料，没有找到足够依据回答这个问题。')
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
        preview_excerpt: '# Chapter 4\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post
    .mockResolvedValueOnce({
      data: createConversationResponse(),
    })
    .mockResolvedValueOnce({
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
      conversation_id: 33,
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
        preview_excerpt: '# Chapter 4\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post
    .mockResolvedValueOnce({
      data: createConversationResponse(),
    })
    .mockResolvedValueOnce({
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

test('summarizes the current document and opens summary citations', async () => {
  const documentDetail = {
    ...createDocumentSummary(),
    document_kind: 'text',
    ocr_required: false,
    preview_excerpt: 'Preview text',
    preview_sections: ['Chapter 4'],
  }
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
      data: documentDetail,
    })
    .mockResolvedValueOnce({
      data: documentDetail,
    })
  mockedApi.post.mockResolvedValueOnce({ data: createDocumentSummaryResponse() })

  const wrapper = mountDashboard()
  await flushPromises()

  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  await (wrapper.vm as any).summarizeCurrentDocument()
  await flushPromises()
  await (wrapper.vm as any).openSummaryCitation(createQACitation())
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/summary',
    undefined,
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).documentSummaryResult.summary).toContain('Retrieval practice helps')
  expect(wrapper.text()).toContain('Retrieval practice helps learners remember')
  expect(wrapper.text()).toContain('章节摘要')
  expect(wrapper.text()).toContain('retrieval practice')
  expect(wrapper.text()).toContain('Review Chapter 4')
  expect(wrapper.text()).toContain('What strengthens memory?')
  expect((wrapper.vm as any).documentDetail.filename).toBe('notes.md')
  expect((wrapper.vm as any).activeSearchResult.section_heading).toBe('Chapter 4')
})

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
  mockedApi.post
    .mockResolvedValueOnce({
      data: createConversationResponse(),
    })
    .mockRejectedValueOnce({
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
  ;(wrapper.vm as any).activeConversationId = 33
  ;(wrapper.vm as any).documentSummaryResult = createDocumentSummaryResponse()
  ;(wrapper.vm as any).summaryErrorMessage = 'Old summary error'

  const workspaceSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
  workspaceSelect.vm.$emit('update:modelValue', 2)
  workspaceSelect.vm.$emit('change', 2)
  await flushPromises()

  expect((wrapper.vm as any).qaQuestion).toBe('')
  expect((wrapper.vm as any).qaResult).toBeNull()
  expect((wrapper.vm as any).qaErrorMessage).toBe('')
  expect((wrapper.vm as any).limitQaToCurrentDocument).toBe(false)
  expect((wrapper.vm as any).activeConversationId).toBeNull()
  expect((wrapper.vm as any).documentSummaryResult).toBeNull()
  expect((wrapper.vm as any).summaryErrorMessage).toBe('')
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
        preview_excerpt: '# Chapter 4\nRetrieval practice strengthens long-term memory.',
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
