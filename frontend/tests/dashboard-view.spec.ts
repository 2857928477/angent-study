import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, test, vi } from 'vitest'

import DashboardView from '../src/views/DashboardView.vue'
import { api } from '../src/api'
import { useSessionStore } from '../src/stores/session'

vi.mock('../src/api', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
  },
}))

const mockedApi = vi.mocked(api, true)
let pinia: ReturnType<typeof createPinia>

function createWorkspace() {
  return { id: 1, name: '默认工作区', owner_user_id: 1 }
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

function mountDashboard() {
  return mount(DashboardView, {
    global: {
      plugins: [pinia],
      stubs: {
        'el-select': { template: '<div><slot /></div>' },
        'el-option': { template: '<div />' },
        'el-upload': { template: '<div><slot /></div>' },
        'el-button': { template: '<button><slot /></button>' },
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
