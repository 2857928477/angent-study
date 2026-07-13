import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
})

export type Workspace = {
  id: number
  name: string
  owner_user_id: number
}

export type DocumentSummary = {
  id: number
  workspace_id: number
  owner_user_id: number
  filename: string
  file_extension: string
  file_hash: string
  storage_path: string
  mime_type: string
  page_count: number
  file_size: number
  status: string
  tags: string[]
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

export type DocumentDetail = DocumentSummary & {
  document_kind: string
  ocr_required: boolean
  preview_excerpt: string
  preview_sections: string[]
}

export type UploadSummary = {
  created: number
  duplicate: number
  refreshed: number
}

export type UploadDocumentsResponse = {
  documents: DocumentDetail[]
  summary: UploadSummary
}

export type SearchResultItem = {
  chunk_id: string
  document_id: number
  workspace_id: number
  text: string
  score: number
  metadata: Record<string, unknown>
  filename: string
  storage_path: string
  section_heading: string
  section_index: number
}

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

export type ConversationTurn = {
  id: number
  question: string
  answer: string
  grounded: boolean
  reason: string | null
  citations: Record<string, unknown>[]
  created_at: string
}

export type ConversationResponse = {
  id: number
  workspace_id: number
  owner_user_id: number
  title: string
  created_at: string
  updated_at: string
  turns: ConversationTurn[]
}

export type UserPreference = {
  default_search_mode: 'hybrid' | 'semantic' | 'keyword'
  answer_language: 'zh-CN' | 'en'
  default_qa_scope: 'workspace' | 'current_document'
  updated_at: string
}

export type QAAskRequest = {
  question: string
  mode?: 'hybrid' | 'semantic' | 'keyword'
  document_id?: number
  conversation_id?: number
}

export type QAAskResponse = {
  question: string
  answer: string
  grounded: boolean
  reason: string | null
  citations: QACitation[]
  conversation_id: number | null
}

export type DocumentSummaryResponse = {
  document_id: number
  summary: string
  key_points: string[]
  section_summaries: Array<{
    heading: string
    summary: string
    citations: QACitation[]
  }>
  keywords: Array<{
    text: string
    citations: QACitation[]
  }>
  review_outline: Array<{
    text: string
    citations: QACitation[]
  }>
  study_questions: Array<{
    question: string
    answer: string
    citations: QACitation[]
  }>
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

export async function createConversation(workspaceId: number, accessToken: string) {
  const { data } = await api.post<ConversationResponse>(
    `/workspaces/${workspaceId}/conversations`,
    {},
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return data
}

export async function listConversations(workspaceId: number, accessToken: string) {
  const { data } = await api.get<ConversationResponse[]>(
    `/workspaces/${workspaceId}/conversations`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  )
  return data
}

export async function renameConversation(
  workspaceId: number,
  conversationId: number,
  title: string,
  accessToken: string,
) {
  const { data } = await api.patch<ConversationResponse>(
    `/workspaces/${workspaceId}/conversations/${conversationId}`,
    { title },
    { headers: { Authorization: `Bearer ${accessToken}` } },
  )
  return data
}

export async function removeConversation(
  workspaceId: number,
  conversationId: number,
  accessToken: string,
) {
  await api.delete(`/workspaces/${workspaceId}/conversations/${conversationId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}

export async function getPreferences(accessToken: string) {
  const { data } = await api.get<UserPreference>('/preferences', {
    headers: { Authorization: `Bearer ${accessToken}` },
  })
  return data
}

export async function updatePreferences(
  payload: Pick<
    UserPreference,
    'default_search_mode' | 'answer_language' | 'default_qa_scope'
  >,
  accessToken: string,
) {
  const { data } = await api.patch<UserPreference>('/preferences', payload, {
    headers: { Authorization: `Bearer ${accessToken}` },
  })
  return data
}

export async function exportDocumentSummary(
  workspaceId: number,
  documentId: number,
  accessToken: string,
) {
  const { data } = await api.get<string>(
    `/workspaces/${workspaceId}/documents/${documentId}/summary/export`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      responseType: 'text',
    },
  )
  return data
}

export async function exportConversation(
  workspaceId: number,
  conversationId: number,
  accessToken: string,
) {
  const { data } = await api.get<string>(
    `/workspaces/${workspaceId}/conversations/${conversationId}/export`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      responseType: 'text',
    },
  )
  return data
}

export async function summarizeDocument(
  workspaceId: number,
  documentId: number,
  accessToken: string,
) {
  const { data } = await api.post<DocumentSummaryResponse>(
    `/workspaces/${workspaceId}/documents/${documentId}/summary`,
    undefined,
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return data
}
