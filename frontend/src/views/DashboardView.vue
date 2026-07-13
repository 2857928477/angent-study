<template>
  <div class="dashboard">
    <aside class="sidebar">
      <div class="brand">
        <p class="eyebrow">工作区</p>
        <h1>学习助手Agent</h1>
        <p class="summary">围绕本地学习资料进行检索、问答、摘要与来源追溯的 Agent 演示台。</p>
      </div>

      <section class="panel">
        <label class="panel-label">当前工作区</label>
        <el-select
          v-model="selectedWorkspaceId"
          placeholder="选择工作区"
          style="width: 100%"
          @change="handleWorkspaceChange"
        >
          <el-option
            v-for="workspace in workspaces"
            :key="workspace.id"
            :label="workspace.name"
            :value="workspace.id"
          />
        </el-select>
        <div class="workspace-actions">
          <el-button
            type="primary"
            data-testid="create-workspace"
            :disabled="isSavingWorkspace || isDeletingWorkspace"
            @click="openCreateWorkspaceDialog"
          >
            新建
          </el-button>
          <el-button
            data-testid="rename-workspace"
            :disabled="!selectedWorkspaceId || isSavingWorkspace || isDeletingWorkspace"
            @click="openRenameWorkspaceDialog"
          >
            重命名
          </el-button>
          <el-button
            type="danger"
            data-testid="delete-workspace"
            :disabled="!selectedWorkspaceId || isSavingWorkspace || isDeletingWorkspace"
            @click="openDeleteWorkspaceDialog"
          >
            删除
          </el-button>
        </div>
        <p v-if="workspaceErrorMessage" class="panel-hint error-hint">
          {{ workspaceErrorMessage }}
        </p>
      </section>

      <section class="panel">
        <label class="panel-label">导入文档</label>
        <el-upload action="" :http-request="uploadDocuments" multiple :show-file-list="false">
          <el-button type="primary" class="upload-button">上传文档</el-button>
        </el-upload>
        <p class="panel-hint">首版支持 PDF、DOCX、TXT、MD 和扫描件 OCR。</p>
        <p v-if="uploadErrorMessage" class="panel-hint error-hint">{{ uploadErrorMessage }}</p>
        <p v-if="lastUploadSummary" class="panel-hint">
          最近导入：新增 {{ lastUploadSummary.created }}，重复 {{ lastUploadSummary.duplicate }}，更新
          {{ lastUploadSummary.refreshed }}
        </p>
      </section>

      <section class="panel">
        <label class="panel-label">个人偏好</label>
        <el-select v-model="searchMode" placeholder="默认检索模式" style="width: 100%">
          <el-option label="混合检索" value="hybrid" />
          <el-option label="语义检索" value="semantic" />
          <el-option label="关键词检索" value="keyword" />
        </el-select>
        <el-select v-model="answerLanguage" placeholder="回答语言" style="width: 100%">
          <el-option label="中文" value="zh-CN" />
          <el-option label="English" value="en" />
        </el-select>
        <el-select v-model="defaultQaScope" placeholder="默认问答范围" style="width: 100%">
          <el-option label="当前工作区" value="workspace" />
          <el-option label="当前文档" value="current_document" />
        </el-select>
        <div class="panel-actions">
          <el-button
            type="primary"
            data-testid="load-preferences"
            :loading="isSavingPreferences"
            @click="loadUserPreferences"
          >
            加载
          </el-button>
          <el-button type="primary" :loading="isSavingPreferences" @click="saveUserPreferences">
            保存
          </el-button>
        </div>
      </section>

      <section class="panel stats">
        <div>
          <span class="stats-label">文档数</span>
          <strong>{{ documents.length }}</strong>
        </div>
        <div>
          <span class="stats-label">处理中</span>
          <strong>{{ processingCount }}</strong>
        </div>
      </section>
    </aside>

    <main class="content">
      <header class="content-header">
        <div>
          <p class="eyebrow">文档库</p>
          <h2>文档库</h2>
        </div>
        <div class="content-actions">
          <el-input v-model="searchKeyword" placeholder="筛选文件名或标签" clearable />
          <el-input v-model="documentTagFilter" placeholder="标签，例如 study" clearable />
          <el-input v-model="documentExtensionFilter" placeholder="扩展名，例如 pdf" clearable />
          <el-select v-model="statusFilter" placeholder="全部状态" style="width: 140px">
            <el-option label="全部状态" value="all" />
            <el-option label="排队中" value="pending" />
            <el-option label="处理中" value="processing" />
            <el-option label="已完成" value="completed" />
            <el-option label="失败" value="failed" />
          </el-select>
          <el-button plain :loading="isReindexingWorkspace" @click="reindexWorkspace">
            重建工作区索引
          </el-button>
          <el-button plain @click="refreshDocuments" :loading="isLoadingDocuments">刷新状态</el-button>
        </div>
      </header>

      <section class="search-shell">
        <div class="search-shell__header">
          <div>
            <p class="eyebrow">知识检索</p>
            <h3>检索与来源定位</h3>
          </div>
          <div class="search-controls">
            <el-input v-model="knowledgeQuery" placeholder="搜索知识库片段" clearable />
            <el-input
              v-model="knowledgeTagFilter"
              placeholder="标签筛选，例如 study, chapter-1"
              clearable
            />
            <el-input
              v-model="knowledgeExtensionFilter"
              placeholder="扩展名，例如 md"
              clearable
            />
            <el-button
              :disabled="!documentDetail"
              :type="limitKnowledgeSearchToCurrentDocument ? 'primary' : 'default'"
              @click="toggleKnowledgeSearchScope"
            >
              当前文档
            </el-button>
            <el-select v-model="searchMode" placeholder="检索模式" style="width: 140px">
              <el-option label="混合检索" value="hybrid" />
              <el-option label="语义检索" value="semantic" />
              <el-option label="关键词检索" value="keyword" />
            </el-select>
            <el-button type="primary" :loading="isSearchingKnowledge" @click="runKnowledgeSearch">
              开始检索
            </el-button>
          </div>
        </div>

        <div v-if="searchResults.length" class="search-result-list">
          <article
            v-for="result in searchResults"
            :key="result.chunk_id"
            class="search-result-card"
            @click="openSearchResult(result)"
          >
            <div class="search-result-card__header">
              <strong>{{ result.filename }}</strong>
              <span class="search-score">相关度 {{ result.score.toFixed(2) }}</span>
            </div>
            <p class="search-location">
              {{ result.section_heading || '未定位章节' }}
              <span>·</span>
              {{ result.storage_path }}
            </p>
            <pre class="excerpt">{{ result.text }}</pre>
          </article>
        </div>
        <p v-else class="section-hint">
          {{ knowledgeQuery ? '当前检索还没有命中结果。' : '输入关键词后即可查看命中片段和来源定位。' }}
        </p>
      </section>

      <section class="qa-shell">
        <div class="qa-shell__header">
          <div>
            <p class="eyebrow">知识问答</p>
            <h3>可信回答</h3>
          </div>
          <div class="search-controls">
            <el-button
              :disabled="!documentDetail"
              :type="limitQaToCurrentDocument ? 'primary' : 'default'"
              @click="toggleQaScope"
            >
              当前文档
            </el-button>
            <el-button plain :disabled="isAskingQuestion" @click="startNewConversation">
              新建对话
            </el-button>
            <el-input
              v-model="qaQuestion"
              placeholder="围绕当前资料提一个问题"
              clearable
            />
            <el-button type="primary" :loading="isAskingQuestion" @click="askDashboardQuestion">
              提问
            </el-button>
          </div>
        </div>

        <div class="conversation-controls">
          <el-select
            v-model="activeConversationId"
            placeholder="选择历史对话"
            clearable
            @change="selectConversation"
          >
            <el-option
              v-for="conversation in conversations"
              :key="conversation.id"
              :label="conversation.title"
              :value="conversation.id"
            />
          </el-select>
          <el-input v-model="conversationTitleDraft" placeholder="对话标题" maxlength="120" />
          <el-button plain :loading="isManagingConversation" @click="loadConversations">
            刷新对话
          </el-button>
          <el-button
            plain
            :disabled="!activeConversationId || !conversationTitleDraft.trim()"
            :loading="isManagingConversation"
            @click="renameActiveConversation"
          >
            重命名
          </el-button>
          <el-button
            type="danger"
            plain
            :disabled="!activeConversationId"
            :loading="isManagingConversation"
            @click="deleteActiveConversation"
          >
            删除对话
          </el-button>
          <el-button
            plain
            :disabled="!activeConversationId"
            :loading="isExportingMarkdown"
            @click="exportActiveConversation"
          >
            导出对话
          </el-button>
        </div>
        <p v-if="qaErrorMessage" class="section-hint error-hint">{{ qaErrorMessage }}</p>
        <article v-if="qaResult" class="qa-result-card">
          <p class="qa-result-status" :data-grounded="qaResult.grounded">
            {{ qaResult.grounded ? '可信回答' : '依据不足' }}
          </p>
          <p v-if="activeConversationId" class="section-hint">
            当前对话 #{{ activeConversationId }}
          </p>
          <pre class="excerpt">{{ qaResult.answer }}</pre>
          <div v-if="qaResult.citations.length" class="citation-list">
            <button
              v-for="citation in qaResult.citations"
              :key="citation.chunk_id"
              class="citation-card"
              type="button"
              @click="openQaCitation(citation)"
            >
              <strong>{{ citation.filename }}</strong>
              <p class="search-location">
                {{ citation.section_heading || '未定位章节' }}
                <span>·</span>
                {{ citation.storage_path }}
              </p>
              <pre class="excerpt">{{ citation.excerpt }}</pre>
            </button>
          </div>
        </article>
        <p v-else class="section-hint">
          输入问题后，系统会基于已入库资料生成带来源引用的回答。
        </p>
      </section>

      <section class="table-shell">
        <div v-if="isLoadingDocuments" class="loading-shell">
          <el-skeleton :rows="6" animated />
        </div>
        <div v-else-if="documents.length === 0" class="empty-shell">
          <el-empty description="当前工作区还没有文档，先上传一份资料试试。" />
        </div>
        <div v-else-if="filteredDocuments.length === 0" class="empty-shell">
          <el-empty description="没有符合当前筛选条件的文档。" />
        </div>
        <div v-else class="document-list">
          <article
            v-for="document in filteredDocuments"
            :key="document.id"
            class="document-card"
            @click="openDocumentDetail(document.id)"
          >
            <div class="document-card__header">
              <div>
                <h3>{{ document.filename }}</h3>
                <p>{{ document.storage_path }}</p>
              </div>
              <span class="status-pill" :data-status="document.status">{{ statusLabel(document.status) }}</span>
            </div>
            <dl class="meta-grid">
              <div>
                <dt>类型</dt>
                <dd>{{ document.file_extension.toUpperCase() }}</dd>
              </div>
              <div>
                <dt>大小</dt>
                <dd>{{ formatFileSize(document.file_size) }}</dd>
              </div>
              <div>
                <dt>标签</dt>
                <dd>{{ document.tags.length ? document.tags.join('、') : '未设置' }}</dd>
              </div>
            </dl>
            <p
              v-if="document.status === 'failed'"
              class="panel-hint error-hint document-card__failure"
            >
              {{ getDocumentFailureMessage(document) }}
            </p>
          </article>
        </div>
      </section>
    </main>

    <el-dialog
      v-model="isWorkspaceDialogOpen"
      :title="workspaceDialogMode === 'create' ? '新建工作区' : '重命名工作区'"
      width="min(420px, 92vw)"
    >
      <el-input
        v-model="workspaceNameDraft"
        maxlength="120"
        placeholder="输入工作区名称"
        @keyup.enter="submitWorkspace"
      />
      <p v-if="workspaceErrorMessage" class="panel-hint error-hint workspace-dialog-error">
        {{ workspaceErrorMessage }}
      </p>
      <template #footer>
        <div class="dialog-actions">
          <el-button :disabled="isSavingWorkspace" @click="isWorkspaceDialogOpen = false">
            取消
          </el-button>
          <el-button type="primary" :loading="isSavingWorkspace" @click="submitWorkspace">
            确定
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="isWorkspaceDeleteDialogOpen" title="删除工作区" width="min(420px, 92vw)">
      <p class="section-hint">
        仅可删除没有文档和对话的空工作区。确认删除“{{ currentWorkspaceName }}”吗？
      </p>
      <p v-if="workspaceErrorMessage" class="panel-hint error-hint workspace-dialog-error">
        {{ workspaceErrorMessage }}
      </p>
      <template #footer>
        <div class="dialog-actions">
          <el-button
            :disabled="isDeletingWorkspace"
            @click="isWorkspaceDeleteDialogOpen = false"
          >
            取消
          </el-button>
          <el-button type="danger" :loading="isDeletingWorkspace" @click="deleteCurrentWorkspace">
            确认删除
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-drawer v-model="isDetailOpen" size="42%" :with-header="false">
      <div v-if="documentDetail" class="detail-panel">
        <header class="detail-header">
          <div>
            <p class="eyebrow">文档详情</p>
            <h2>{{ documentDetail.filename }}</h2>
            <p class="detail-path">{{ documentDetail.storage_path }}</p>
          </div>
          <span class="status-pill" :data-status="documentDetail.status">
            {{ statusLabel(documentDetail.status) }}
          </span>
        </header>

        <section class="detail-section">
          <h3>文档属性</h3>
          <div class="detail-grid">
            <div>
              <span>文档类型</span>
              <strong>{{ documentDetail.document_kind }}</strong>
            </div>
            <div>
              <span>OCR</span>
              <strong>{{ documentDetail.ocr_required ? '需要处理' : '无需处理' }}</strong>
            </div>
            <div>
              <span>页数</span>
              <strong>{{ documentDetail.page_count || '未记录' }}</strong>
            </div>
            <div>
              <span>Hash</span>
              <strong>{{ documentDetail.file_hash }}</strong>
            </div>
          </div>
        </section>

        <section class="detail-section">
          <h3>文档名称</h3>
          <p class="section-hint">保留原始扩展名，只更新文档名称并自动重建索引。</p>
          <el-input v-model="filenameDraft" placeholder="例如：chapter-1-notes.md" />
        </section>

        <section class="detail-section">
          <h3>标签管理</h3>
          <p class="section-hint">用英文逗号分隔多个标签，保存后会同步回 SQLite 元数据。</p>
          <el-input v-model="tagDraft" placeholder="例如：study, chapter-1" />
          <div class="tag-list">
            <el-tag v-for="tag in documentDetail.tags" :key="tag" effect="plain">{{ tag }}</el-tag>
          </div>
        </section>

        <section class="detail-section">
          <h3>预览摘录</h3>
          <pre class="excerpt">{{ documentDetail.preview_excerpt || '暂无可预览内容。' }}</pre>
        </section>

        <p v-if="summaryErrorMessage" class="panel-hint error-hint">{{ summaryErrorMessage }}</p>
        <section v-if="documentSummaryResult" class="detail-section summary-result">
          <div class="detail-header">
            <h3>文档摘要</h3>
            <el-button plain :loading="isExportingMarkdown" @click="exportCurrentSummary">
              导出摘要
            </el-button>
          </div>
          <p class="qa-result-status" :data-grounded="documentSummaryResult.grounded">
            {{ documentSummaryResult.grounded ? '可信摘要' : '依据不足' }}
          </p>
          <pre class="excerpt">{{ documentSummaryResult.summary }}</pre>
          <ul v-if="documentSummaryResult.key_points.length" class="summary-points">
            <li v-for="point in documentSummaryResult.key_points" :key="point">{{ point }}</li>
          </ul>
          <div v-if="documentSummaryResult.section_summaries.length" class="study-block">
            <h4>章节摘要</h4>
            <div v-for="section in documentSummaryResult.section_summaries" :key="section.heading">
              <strong>{{ section.heading }}</strong>
              <p>{{ section.summary }}</p>
              <button
                v-if="section.citations.length"
                class="source-link"
                type="button"
                @click="openGroundedItemCitation(section.citations)"
              >
                查看来源
              </button>
            </div>
          </div>
          <div v-if="documentSummaryResult.keywords.length" class="study-block">
            <h4>关键词</h4>
            <div class="tag-list">
              <el-tag v-for="keyword in documentSummaryResult.keywords" :key="keyword.text" effect="plain">
                {{ keyword.text }}
              </el-tag>
            </div>
          </div>
          <div v-if="documentSummaryResult.review_outline.length" class="study-block">
            <h4>复习提纲</h4>
            <ol class="summary-points">
              <li v-for="item in documentSummaryResult.review_outline" :key="item.text">
                {{ item.text }}
                <button
                  v-if="item.citations.length"
                  class="source-link"
                  type="button"
                  @click="openGroundedItemCitation(item.citations)"
                >
                  来源
                </button>
              </li>
            </ol>
          </div>
          <div v-if="documentSummaryResult.study_questions.length" class="study-block">
            <h4>自测问题</h4>
            <div v-for="item in documentSummaryResult.study_questions" :key="item.question">
              <strong>{{ item.question }}</strong>
              <p>{{ item.answer }}</p>
              <button
                v-if="item.citations.length"
                class="source-link"
                type="button"
                @click="openGroundedItemCitation(item.citations)"
              >
                查看来源
              </button>
            </div>
          </div>
          <div v-if="documentSummaryResult.citations.length" class="citation-list">
            <button
              v-for="citation in documentSummaryResult.citations"
              :key="citation.chunk_id"
              class="citation-card"
              type="button"
              @click="openSummaryCitation(citation)"
            >
              <strong>{{ citation.filename }}</strong>
              <p class="search-location">
                {{ citation.section_heading || '未定位章节' }}
                <span>·</span>
                {{ citation.storage_path }}
              </p>
              <pre class="excerpt">{{ citation.excerpt }}</pre>
            </button>
          </div>
        </section>

        <section v-if="activeSearchResult" class="detail-section">
          <h3>命中来源</h3>
          <p class="section-hint">
            {{ activeSearchResult.section_heading || '未定位章节' }}
            <span>·</span>
            {{ activeSearchResult.storage_path }}
          </p>
          <pre class="excerpt">{{ activeSearchResult.text }}</pre>
        </section>

        <section
          v-if="documentDetail.status === 'failed' && ocrErrorMessage"
          class="detail-section"
        >
          <h3>失败信息</h3>
          <p class="section-hint error-hint">{{ ocrErrorMessage }}</p>
        </section>

        <section class="detail-section">
          <h3>章节定位</h3>
          <div v-if="documentDetail.preview_sections.length" class="section-list">
            <span
              v-for="section in documentDetail.preview_sections"
              :key="section"
              class="section-chip"
              :class="{ 'section-chip--active': activePreviewSection === section }"
            >
              {{ section }}
            </span>
          </div>
          <p v-else class="section-hint">当前文档还没有可展示的章节结构。</p>
        </section>
      </div>
      <template #footer>
        <div class="detail-footer">
          <el-button type="primary" plain :loading="isRenamingDocument" @click="renameDocument">
            重命名文档
          </el-button>
          <el-button type="warning" plain :loading="isReindexingDocument" @click="reindexDocument">
            {{ documentDetail?.status === 'failed' ? '重试入库' : '重建索引' }}
          </el-button>
          <el-button
            plain
            :disabled="!documentDetail || documentDetail.status !== 'completed'"
            :loading="isSummarizingDocument"
            @click="summarizeCurrentDocument"
          >
            生成摘要
          </el-button>
          <el-button type="danger" plain :loading="isDeletingDocument" @click="deleteDocument">
            删除文档
          </el-button>
          <el-button @click="isDetailOpen = false">关闭</el-button>
          <el-button type="primary" :loading="isSavingTags" @click="saveTags">保存标签</el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import type { UploadRequestOptions } from 'element-plus'
import {
  api,
  askWorkspaceQuestion as requestWorkspaceQuestion,
  createConversation,
  exportConversation,
  exportDocumentSummary,
  getPreferences,
  listConversations,
  removeConversation,
  renameConversation,
  summarizeDocument,
  updatePreferences,
  type ConversationResponse,
  type DocumentDetail,
  type DocumentSummaryResponse,
  type DocumentSummary,
  type QACitation,
  type QAAskResponse,
  type SearchResultItem,
  type UploadDocumentsResponse,
  type UploadSummary,
  type Workspace,
} from '../api'
import { useSessionStore } from '../stores/session'

const STATUS_POLL_MS = 2000

const session = useSessionStore()
const workspaces = ref<Workspace[]>([])
const documents = ref<DocumentSummary[]>([])
const selectedWorkspaceId = ref<number | null>(null)
const workspaceDialogMode = ref<'create' | 'rename'>('create')
const workspaceNameDraft = ref('')
const workspaceErrorMessage = ref('')
const isWorkspaceDialogOpen = ref(false)
const isWorkspaceDeleteDialogOpen = ref(false)
const isSavingWorkspace = ref(false)
const isDeletingWorkspace = ref(false)
const documentDetail = ref<DocumentDetail | null>(null)
const activeSearchResult = ref<SearchResultItem | null>(null)
const searchResults = ref<SearchResultItem[]>([])
const isDetailOpen = ref(false)
const isLoadingDocuments = ref(false)
const isLoadingDetail = ref(false)
const isSavingTags = ref(false)
const isRenamingDocument = ref(false)
const isReindexingDocument = ref(false)
const isReindexingWorkspace = ref(false)
const isDeletingDocument = ref(false)
const isSearchingKnowledge = ref(false)
const filenameDraft = ref('')
const tagDraft = ref('')
const documentTagFilter = ref('')
const documentExtensionFilter = ref('')
const lastUploadSummary = ref<UploadSummary | null>(null)
const uploadErrorMessage = ref('')
const knowledgeQuery = ref('')
const knowledgeTagFilter = ref('')
const knowledgeExtensionFilter = ref('')
const limitKnowledgeSearchToCurrentDocument = ref(false)
const searchMode = ref<'hybrid' | 'semantic' | 'keyword'>('hybrid')
const statusPollTimer = ref<number | null>(null)
const isPollingStatus = ref(false)
const searchKeyword = ref('')
const statusFilter = ref<'all' | 'pending' | 'processing' | 'completed' | 'failed'>('all')
const qaQuestion = ref('')
const isAskingQuestion = ref(false)
const qaResult = ref<QAAskResponse | null>(null)
const qaErrorMessage = ref('')
const limitQaToCurrentDocument = ref(false)
const activeConversationId = ref<number | null>(null)
const conversations = ref<ConversationResponse[]>([])
const conversationTitleDraft = ref('')
const isManagingConversation = ref(false)
const answerLanguage = ref<'zh-CN' | 'en'>('zh-CN')
const defaultQaScope = ref<'workspace' | 'current_document'>('workspace')
const isSavingPreferences = ref(false)
const isExportingMarkdown = ref(false)
const documentSummaryResult = ref<DocumentSummaryResponse | null>(null)
const isSummarizingDocument = ref(false)
const summaryErrorMessage = ref('')

const currentWorkspaceName = computed(
  () => workspaces.value.find((item) => item.id === selectedWorkspaceId.value)?.name ?? '',
)

function isDocumentProcessing(status: string | null | undefined) {
  return status === 'pending' || status === 'processing'
}

const processingCount = computed(() =>
  documents.value.filter((document) => isDocumentProcessing(document.status)).length,
)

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

const filteredDocuments = computed(() => {
  const keyword = searchKeyword.value.trim().toLowerCase()
  const extension = documentExtensionFilter.value.trim().toLowerCase().replace(/^\.+/, '')
  const tags = parseTags(documentTagFilter.value).map((tag) => tag.toLowerCase())
  return documents.value.filter((document) => {
    const matchesStatus =
      statusFilter.value === 'all' ? true : document.status === statusFilter.value
    if (!matchesStatus) return false

    const documentTags = document.tags.map((tag) => tag.toLowerCase())
    const matchesTags = tags.length === 0 ? true : tags.every((tag) => documentTags.includes(tag))
    if (!matchesTags) return false

    const matchesExtension = extension ? document.file_extension.toLowerCase() === extension : true
    if (!matchesExtension) return false

    if (!keyword) return true

    const haystacks = [
      document.filename,
      document.file_extension,
      document.storage_path,
      ...documentTags,
    ].map((item) => item.toLowerCase())
    return haystacks.some((item) => item.includes(keyword))
  })
})

const ocrErrorMessage = computed(() => getDocumentFailureMessage(documentDetail.value))

const activePreviewSection = computed(() => {
  if (!documentDetail.value || documentDetail.value.status !== 'completed') {
    return ''
  }
  const activeSectionHeading = activeSearchResult.value?.section_heading?.trim() ?? ''
  if (!activeSectionHeading) {
    return ''
  }
  return documentDetail.value.preview_sections.find((section) => section === activeSectionHeading) ?? ''
})

function authHeader() {
  return { Authorization: `Bearer ${session.accessToken}` }
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function statusLabel(status: string) {
  if (status === 'completed') return '已完成'
  if (status === 'processing') return '处理中'
  if (status === 'failed') return '失败'
  if (status === 'pending') return '排队中'
  return status
}

function errorDetail(error: unknown) {
  if (typeof error !== 'object' || error === null) return ''
  const response = (error as { response?: { data?: { detail?: unknown } } }).response
  const detail = response?.data?.detail
  return typeof detail === 'string' ? detail : ''
}

function clearStatusPolling() {
  if (statusPollTimer.value !== null) {
    window.clearInterval(statusPollTimer.value)
    statusPollTimer.value = null
  }
}

function shouldPollDocumentState() {
  return (
    documents.value.some((document) => isDocumentProcessing(document.status)) ||
    isDocumentProcessing(documentDetail.value?.status)
  )
}

function syncStatusPolling() {
  if (!shouldPollDocumentState()) {
    clearStatusPolling()
    return
  }
  if (statusPollTimer.value !== null) return
  statusPollTimer.value = window.setInterval(() => {
    void pollDocumentState()
  }, STATUS_POLL_MS)
}

function syncDocumentSummary(data: DocumentDetail) {
  documents.value = documents.value.map((document) =>
    document.id === data.id
      ? {
          ...document,
          filename: data.filename,
          file_extension: data.file_extension,
          storage_path: data.storage_path,
          status: data.status,
          tags: data.tags,
        }
      : document,
  )
  syncSearchResultMetadata(data)
}

function syncSearchResultMetadata(
  data: Pick<DocumentDetail, 'id' | 'filename' | 'storage_path' | 'status'>,
) {
  if (data.status !== 'completed') {
    clearSearchContextForDocument(data.id)
    return
  }
  searchResults.value = searchResults.value.map((result) =>
    result.document_id === data.id
      ? {
          ...result,
          filename: data.filename,
          storage_path: data.storage_path,
          metadata: {
            ...result.metadata,
            document_path: data.storage_path,
          },
        }
      : result,
  )
  if (activeSearchResult.value?.document_id === data.id) {
    activeSearchResult.value = {
      ...activeSearchResult.value,
      filename: data.filename,
      storage_path: data.storage_path,
      metadata: {
        ...activeSearchResult.value.metadata,
        document_path: data.storage_path,
      },
    }
  }
}

function syncSearchContextFromDocuments(items: DocumentSummary[]) {
  const documentsById = new Map(items.map((document) => [document.id, document] as const))

  searchResults.value = searchResults.value.flatMap((result) => {
    const document = documentsById.get(result.document_id)
    if (!document || document.status !== 'completed') {
      return []
    }
    return [
      {
        ...result,
        filename: document.filename,
        storage_path: document.storage_path,
        metadata: {
          ...result.metadata,
          document_path: document.storage_path,
        },
      },
    ]
  })

  if (activeSearchResult.value) {
    const document = documentsById.get(activeSearchResult.value.document_id)
    if (!document || document.status !== 'completed') {
      activeSearchResult.value = null
      return
    }
    activeSearchResult.value = {
      ...activeSearchResult.value,
      filename: document.filename,
      storage_path: document.storage_path,
      metadata: {
        ...activeSearchResult.value.metadata,
        document_path: document.storage_path,
      },
    }
  }
}

function clearSearchContextForDocument(documentId: number) {
  searchResults.value = searchResults.value.filter((result) => result.document_id !== documentId)
  if (activeSearchResult.value?.document_id === documentId) {
    activeSearchResult.value = null
  }
}

function syncActiveSearchResultWithResults() {
  if (!activeSearchResult.value) return
  const latestResult = searchResults.value.find(
    (result) => result.chunk_id === activeSearchResult.value?.chunk_id,
  )
  if (!latestResult) {
    activeSearchResult.value = null
    return
  }
  activeSearchResult.value = latestResult
}

async function loadWorkspaces() {
  const { data } = await api.get('/workspaces', { headers: authHeader() })
  workspaces.value = data.items
  const preferredWorkspaceId = session.currentWorkspace?.id ?? selectedWorkspaceId.value
  const selectedWorkspace =
    workspaces.value.find((item) => item.id === preferredWorkspaceId) ?? workspaces.value[0] ?? null
  selectedWorkspaceId.value = selectedWorkspace?.id ?? null
  session.currentWorkspace = selectedWorkspace
}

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

function openDeleteWorkspaceDialog() {
  if (!selectedWorkspaceId.value) return
  workspaceErrorMessage.value = ''
  isWorkspaceDeleteDialogOpen.value = true
}

async function submitWorkspace() {
  const name = workspaceNameDraft.value.trim()
  if (!name) {
    workspaceErrorMessage.value = '请输入工作区名称。'
    return
  }

  isSavingWorkspace.value = true
  workspaceErrorMessage.value = ''
  try {
    if (workspaceDialogMode.value === 'create') {
      const { data } = await api.post<Workspace>(
        '/workspaces',
        { name },
        { headers: authHeader() },
      )
      workspaces.value = [...workspaces.value, data]
      selectedWorkspaceId.value = data.id
      await handleWorkspaceChange(data.id)
    } else {
      if (!selectedWorkspaceId.value) return
      const { data } = await api.patch<Workspace>(
        `/workspaces/${selectedWorkspaceId.value}`,
        { name },
        { headers: authHeader() },
      )
      workspaces.value = workspaces.value.map((item) => (item.id === data.id ? data : item))
      session.currentWorkspace = data
    }
    isWorkspaceDialogOpen.value = false
    workspaceNameDraft.value = ''
  } catch (error) {
    workspaceErrorMessage.value = extractErrorMessage(error, '无法保存工作区。')
  } finally {
    isSavingWorkspace.value = false
  }
}

async function deleteCurrentWorkspace() {
  const workspaceId = selectedWorkspaceId.value
  if (!workspaceId) return

  isDeletingWorkspace.value = true
  workspaceErrorMessage.value = ''
  try {
    await api.delete(`/workspaces/${workspaceId}`, { headers: authHeader() })
    workspaces.value = workspaces.value.filter((item) => item.id !== workspaceId)
    const nextWorkspaceId = workspaces.value[0]?.id ?? null
    selectedWorkspaceId.value = nextWorkspaceId
    isWorkspaceDeleteDialogOpen.value = false
    await handleWorkspaceChange(nextWorkspaceId)
  } catch (error) {
    workspaceErrorMessage.value = extractErrorMessage(error, '无法删除工作区。')
  } finally {
    isDeletingWorkspace.value = false
  }
}

async function loadDocuments({ syncPolling = true }: { syncPolling?: boolean } = {}) {
  if (!selectedWorkspaceId.value) {
    documents.value = []
    if (syncPolling) syncStatusPolling()
    return
  }

  isLoadingDocuments.value = true
  try {
    const { data } = await api.get(`/workspaces/${selectedWorkspaceId.value}/documents`, {
      headers: authHeader(),
    })
    documents.value = data.items
    syncSearchContextFromDocuments(documents.value)
  } finally {
    isLoadingDocuments.value = false
    if (syncPolling) syncStatusPolling()
  }
}

async function loadDocumentDetail(
  documentId: number,
  { open = false, syncPolling = true }: { open?: boolean; syncPolling?: boolean } = {},
) {
  if (!selectedWorkspaceId.value) return

  isLoadingDetail.value = true
  try {
    const previousDocumentId = documentDetail.value?.id ?? null
    const { data } = await api.get(
      `/workspaces/${selectedWorkspaceId.value}/documents/${documentId}`,
      { headers: authHeader() },
    )
    documentDetail.value = data
    if (previousDocumentId !== data.id) {
      documentSummaryResult.value = null
      summaryErrorMessage.value = ''
    }
    syncSearchResultMetadata(data)
    filenameDraft.value = data.filename
    tagDraft.value = data.tags.join(', ')
    if (open) {
      isDetailOpen.value = true
    }
  } catch (error) {
    if (errorDetail(error) === 'Document not found') {
      documents.value = documents.value.filter((document) => document.id !== documentId)
      clearSearchContextForDocument(documentId)
      documentDetail.value = null
      filenameDraft.value = ''
      tagDraft.value = ''
      isDetailOpen.value = false
      return
    }
    throw error
  } finally {
    isLoadingDetail.value = false
    if (syncPolling) syncStatusPolling()
  }
}

async function refreshDocuments() {
  await loadDocuments()
  if (documentDetail.value && isDetailOpen.value) {
    await loadDocumentDetail(documentDetail.value.id)
  }
}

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

async function openDocumentDetail(documentId: number) {
  activeSearchResult.value = null
  await loadDocumentDetail(documentId, { open: true })
}

async function openSearchResult(result: SearchResultItem) {
  activeSearchResult.value = result
  await loadDocumentDetail(result.document_id, { open: true })
}

function parseTags(input: string) {
  return [...new Set(input.split(',').map((item) => item.trim()).filter(Boolean))]
}

function extractErrorMessage(error: unknown, fallback: string) {
  if (typeof error === 'object' && error !== null) {
    const response = (error as { response?: { data?: { detail?: unknown } } }).response
    const detail = response?.data?.detail
    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }
  }
  return fallback
}

function clearQaState({ clearQuestion = true }: { clearQuestion?: boolean } = {}) {
  if (clearQuestion) {
    qaQuestion.value = ''
  }
  qaResult.value = null
  qaErrorMessage.value = ''
  limitQaToCurrentDocument.value = false
  activeConversationId.value = null
  conversations.value = []
  conversationTitleDraft.value = ''
  documentSummaryResult.value = null
  summaryErrorMessage.value = ''
}

function toggleKnowledgeSearchScope() {
  if (!documentDetail.value) return
  limitKnowledgeSearchToCurrentDocument.value = !limitKnowledgeSearchToCurrentDocument.value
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

function toggleQaScope() {
  if (!documentDetail.value) return
  limitQaToCurrentDocument.value = !limitQaToCurrentDocument.value
}

async function openQaCitation(citation: QACitation) {
  activeSearchResult.value = buildQaCitationResult(citation)
  await loadDocumentDetail(citation.document_id, { open: true })
}

async function openSummaryCitation(citation: QACitation) {
  activeSearchResult.value = buildQaCitationResult(citation)
  await loadDocumentDetail(citation.document_id, { open: true })
}

async function openGroundedItemCitation(citations: QACitation[]) {
  const citation = citations[0]
  if (!citation) return
  await openSummaryCitation(citation)
}

async function runKnowledgeSearch() {
  if (!selectedWorkspaceId.value || !knowledgeQuery.value.trim()) {
    searchResults.value = []
    activeSearchResult.value = null
    return
  }

  isSearchingKnowledge.value = true
  try {
    const tags = parseTags(knowledgeTagFilter.value)
    const fileExtension = knowledgeExtensionFilter.value.trim().toLowerCase().replace(/^\.+/, '')
    const { data } = await api.get(`/workspaces/${selectedWorkspaceId.value}/search`, {
      headers: authHeader(),
      params: {
        q: knowledgeQuery.value.trim(),
        mode: searchMode.value,
        ...(tags.length ? { tags } : {}),
        ...(fileExtension ? { file_extension: fileExtension } : {}),
        ...(limitKnowledgeSearchToCurrentDocument.value && documentDetail.value
          ? { document_id: documentDetail.value.id }
          : {}),
      },
    })
    searchResults.value = data.items
    syncActiveSearchResultWithResults()
  } finally {
    isSearchingKnowledge.value = false
  }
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
    const conversationId = await ensureActiveConversation()
    if (!conversationId) return
    qaResult.value = await requestWorkspaceQuestion(
      selectedWorkspaceId.value,
      {
        question,
        mode: searchMode.value,
        conversation_id: conversationId,
        ...(limitQaToCurrentDocument.value && documentDetail.value
          ? { document_id: documentDetail.value.id }
          : {}),
      },
      session.accessToken,
    )
    activeConversationId.value = qaResult.value.conversation_id ?? conversationId
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(
      error,
      '当前无法完成知识问答，请确认后端服务和模型配置是否正常。',
    )
  } finally {
    isAskingQuestion.value = false
  }
}

async function ensureActiveConversation() {
  if (!selectedWorkspaceId.value) return null
  if (activeConversationId.value) return activeConversationId.value
  const conversation = await createConversation(selectedWorkspaceId.value, session.accessToken)
  activeConversationId.value = conversation.id
  conversations.value = [conversation, ...conversations.value.filter((item) => item.id !== conversation.id)]
  conversationTitleDraft.value = conversation.title
  return conversation.id
}

function startNewConversation() {
  activeConversationId.value = null
  conversationTitleDraft.value = ''
  qaResult.value = null
  qaErrorMessage.value = ''
  qaQuestion.value = ''
}

function selectConversation(conversationId: number | null) {
  activeConversationId.value = conversationId
  conversationTitleDraft.value =
    conversations.value.find((conversation) => conversation.id === conversationId)?.title ?? ''
  qaResult.value = null
  qaErrorMessage.value = ''
}

async function loadConversations() {
  if (!selectedWorkspaceId.value) return
  isManagingConversation.value = true
  try {
    conversations.value = await listConversations(selectedWorkspaceId.value, session.accessToken)
    selectConversation(activeConversationId.value)
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法加载历史对话。')
  } finally {
    isManagingConversation.value = false
  }
}

async function renameActiveConversation() {
  if (!selectedWorkspaceId.value || !activeConversationId.value) return
  const title = conversationTitleDraft.value.trim()
  if (!title) return
  isManagingConversation.value = true
  try {
    const updated = await renameConversation(
      selectedWorkspaceId.value,
      activeConversationId.value,
      title,
      session.accessToken,
    )
    conversations.value = conversations.value.map((item) =>
      item.id === updated.id ? updated : item,
    )
    conversationTitleDraft.value = updated.title
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法重命名对话。')
  } finally {
    isManagingConversation.value = false
  }
}

async function deleteActiveConversation() {
  if (!selectedWorkspaceId.value || !activeConversationId.value) return
  const conversationId = activeConversationId.value
  isManagingConversation.value = true
  try {
    await removeConversation(selectedWorkspaceId.value, conversationId, session.accessToken)
    conversations.value = conversations.value.filter((item) => item.id !== conversationId)
    startNewConversation()
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法删除对话。')
  } finally {
    isManagingConversation.value = false
  }
}

async function loadUserPreferences() {
  isSavingPreferences.value = true
  try {
    const preference = await getPreferences(session.accessToken)
    searchMode.value = preference.default_search_mode
    answerLanguage.value = preference.answer_language
    defaultQaScope.value = preference.default_qa_scope
    limitQaToCurrentDocument.value =
      preference.default_qa_scope === 'current_document' && documentDetail.value !== null
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法加载个人偏好。')
  } finally {
    isSavingPreferences.value = false
  }
}

async function saveUserPreferences() {
  isSavingPreferences.value = true
  try {
    await updatePreferences(
      {
        default_search_mode: searchMode.value,
        answer_language: answerLanguage.value,
        default_qa_scope: defaultQaScope.value,
      },
      session.accessToken,
    )
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法保存个人偏好。')
  } finally {
    isSavingPreferences.value = false
  }
}

function downloadMarkdown(content: string, filename: string) {
  if (typeof URL.createObjectURL !== 'function') return
  const url = URL.createObjectURL(new Blob([content], { type: 'text/markdown;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}

async function exportActiveConversation() {
  if (!selectedWorkspaceId.value || !activeConversationId.value) return
  isExportingMarkdown.value = true
  try {
    const content = await exportConversation(
      selectedWorkspaceId.value,
      activeConversationId.value,
      session.accessToken,
    )
    downloadMarkdown(content, `conversation-${activeConversationId.value}.md`)
  } catch (error) {
    qaErrorMessage.value = extractErrorMessage(error, '无法导出对话。')
  } finally {
    isExportingMarkdown.value = false
  }
}

async function exportCurrentSummary() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return
  isExportingMarkdown.value = true
  try {
    const content = await exportDocumentSummary(
      selectedWorkspaceId.value,
      documentDetail.value.id,
      session.accessToken,
    )
    downloadMarkdown(content, `document-${documentDetail.value.id}-summary.md`)
  } catch (error) {
    summaryErrorMessage.value = extractErrorMessage(error, '无法导出文档摘要。')
  } finally {
    isExportingMarkdown.value = false
  }
}

async function summarizeCurrentDocument() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return
  summaryErrorMessage.value = ''
  documentSummaryResult.value = null
  isSummarizingDocument.value = true
  try {
    documentSummaryResult.value = await summarizeDocument(
      selectedWorkspaceId.value,
      documentDetail.value.id,
      session.accessToken,
    )
  } catch (error) {
    summaryErrorMessage.value = extractErrorMessage(
      error,
      '当前无法生成文档摘要，请确认文档已完成入库并检查模型配置。',
    )
  } finally {
    isSummarizingDocument.value = false
  }
}

async function saveTags() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return

  isSavingTags.value = true
  try {
    const payload = { tags: parseTags(tagDraft.value) }
    const { data } = await api.patch(
      `/workspaces/${selectedWorkspaceId.value}/documents/${documentDetail.value.id}`,
      payload,
      { headers: authHeader() },
    )
    documentDetail.value = data
    filenameDraft.value = data.filename
    tagDraft.value = data.tags.join(', ')
    syncDocumentSummary(data)
  } finally {
    isSavingTags.value = false
    syncStatusPolling()
  }
}

async function renameDocument() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return

  isRenamingDocument.value = true
  try {
    const { data } = await api.post(
      `/workspaces/${selectedWorkspaceId.value}/documents/${documentDetail.value.id}/rename`,
      { filename: filenameDraft.value.trim() },
      {
        headers: authHeader(),
      },
    )
    documentDetail.value = data
    filenameDraft.value = data.filename
    tagDraft.value = data.tags.join(', ')
    syncDocumentSummary(data)
  } finally {
    isRenamingDocument.value = false
    syncStatusPolling()
  }
}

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
    documentDetail.value = null
    filenameDraft.value = ''
    tagDraft.value = ''
    isDetailOpen.value = false
  } finally {
    isDeletingDocument.value = false
    syncStatusPolling()
  }
}

async function reindexDocument() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return

  isReindexingDocument.value = true
  try {
    const { data } = await api.post(
      `/workspaces/${selectedWorkspaceId.value}/documents/${documentDetail.value.id}/reindex`,
      undefined,
      {
        headers: authHeader(),
      },
    )
    documentDetail.value = data
    filenameDraft.value = data.filename
    tagDraft.value = data.tags.join(', ')
    syncDocumentSummary(data)
  } finally {
    isReindexingDocument.value = false
    syncStatusPolling()
  }
}

async function reindexWorkspace() {
  if (!selectedWorkspaceId.value) return

  isReindexingWorkspace.value = true
  try {
    await api.post(`/workspaces/${selectedWorkspaceId.value}/documents/reindex`, undefined, {
      headers: authHeader(),
    })
    await refreshDocuments()
  } finally {
    isReindexingWorkspace.value = false
    syncStatusPolling()
  }
}

async function uploadDocuments(options: UploadRequestOptions | { file: File }) {
  if (!selectedWorkspaceId.value) return

  const formData = new FormData()
  formData.append('files', options.file)
  try {
    const { data } = await api.post<UploadDocumentsResponse>(
      `/workspaces/${selectedWorkspaceId.value}/documents/upload`,
      formData,
      {
        headers: {
          ...authHeader(),
          'Content-Type': 'multipart/form-data',
        },
      },
    )
    uploadErrorMessage.value = ''
    lastUploadSummary.value = data.summary
    await refreshDocuments()
  } catch (error) {
    lastUploadSummary.value = null
    uploadErrorMessage.value = extractErrorMessage(error, '导入失败，请稍后重试。')
  }
}

async function pollDocumentState() {
  if (isPollingStatus.value || !selectedWorkspaceId.value) return
  if (!shouldPollDocumentState()) {
    clearStatusPolling()
    return
  }

  isPollingStatus.value = true
  try {
    await loadDocuments({ syncPolling: false })
    if (documentDetail.value && isDetailOpen.value) {
      await loadDocumentDetail(documentDetail.value.id, { syncPolling: false })
    }
  } finally {
    isPollingStatus.value = false
    syncStatusPolling()
  }
}

onMounted(async () => {
  await loadWorkspaces()
  await loadDocuments()
})

onUnmounted(() => {
  clearStatusPolling()
})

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
  documentSummaryResult.value = null
  summaryErrorMessage.value = ''
  syncStatusPolling()
})

defineExpose({
  activeConversationId,
  answerLanguage,
  askDashboardQuestion,
  conversationTitleDraft,
  conversations,
  deleteActiveConversation,
  deleteCurrentWorkspace,
  defaultQaScope,
  documentSummaryResult,
  exportActiveConversation,
  exportCurrentSummary,
  documents,
  documentDetail,
  documentExtensionFilter,
  documentTagFilter,
  filteredDocuments,
  filenameDraft,
  isDetailOpen,
  isAskingQuestion,
  isSummarizingDocument,
  lastUploadSummary,
  limitKnowledgeSearchToCurrentDocument,
  limitQaToCurrentDocument,
  loadConversations,
  loadUserPreferences,
  openCreateWorkspaceDialog,
  openRenameWorkspaceDialog,
  openQaCitation,
  openGroundedItemCitation,
  openSummaryCitation,
  qaErrorMessage,
  qaQuestion,
  qaResult,
  renameActiveConversation,
  startNewConversation,
  summarizeCurrentDocument,
  summaryErrorMessage,
  uploadErrorMessage,
  knowledgeExtensionFilter,
  knowledgeQuery,
  knowledgeTagFilter,
  runKnowledgeSearch,
  searchResults,
  searchKeyword,
  searchMode,
  statusFilter,
  tagDraft,
  deleteDocument,
  renameDocument,
  reindexDocument,
  reindexWorkspace,
  loadDocuments,
  openDocumentDetail,
  refreshDocuments,
  saveTags,
  saveUserPreferences,
  selectedWorkspaceId,
  submitWorkspace,
  toggleQaScope,
  toggleKnowledgeSearchScope,
  uploadDocuments,
  workspaceErrorMessage,
  workspaceNameDraft,
  workspaces,
})
</script>

<style scoped>
.dashboard {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 320px 1fr;
  background:
    radial-gradient(circle at top left, rgba(14, 165, 233, 0.12), transparent 24%),
    linear-gradient(135deg, #ecfeff, #f8fafc 38%, #eef2ff);
  color: #0f172a;
}

.sidebar {
  padding: 32px 28px;
  background: linear-gradient(180deg, #082f49, #0f172a 62%, #111827);
  color: #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.brand h1,
.content-header h2,
.detail-header h2,
.search-shell__header h3 {
  margin: 0;
}

.eyebrow {
  margin: 0 0 8px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  font-size: 12px;
  color: #38bdf8;
}

.summary,
.panel-hint,
.detail-path,
.section-hint,
.search-location {
  margin: 0;
  color: #94a3b8;
  line-height: 1.6;
}

.panel {
  padding: 18px;
  border-radius: 22px;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.16);
  backdrop-filter: blur(18px);
}

.panel-label {
  display: block;
  margin-bottom: 10px;
  font-size: 14px;
  color: #cbd5e1;
}

.upload-button {
  width: 100%;
}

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

.workspace-dialog-error {
  margin-top: 12px;
  padding: 10px 12px;
}

.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.stats-label {
  display: block;
  font-size: 12px;
  color: #94a3b8;
  margin-bottom: 8px;
}

.stats strong {
  font-size: 28px;
}

.content {
  padding: 36px;
}

.content-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
  gap: 16px;
}

.content-actions,
.search-controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.search-shell,
.qa-shell,
.table-shell {
  border-radius: 28px;
  padding: 24px;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(148, 163, 184, 0.18);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.08);
}

.search-shell {
  margin-bottom: 20px;
}

.qa-shell {
  margin-bottom: 20px;
}

.search-shell__header,
.qa-shell__header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.search-result-list,
.citation-list,
.document-list {
  display: grid;
  gap: 16px;
}

.search-result-card,
.qa-result-card,
.citation-card,
.document-card {
  padding: 20px;
  border-radius: 22px;
  border: 1px solid #e2e8f0;
  background: linear-gradient(180deg, #ffffff, #f8fafc);
}

.search-result-card {
  cursor: pointer;
}

.citation-card {
  width: 100%;
  text-align: left;
  cursor: pointer;
}

.conversation-controls {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) minmax(180px, 1fr) repeat(3, auto);
  gap: 8px;
  align-items: center;
  margin: 14px 0;
}

@media (max-width: 900px) {
  .conversation-controls {
    grid-template-columns: 1fr;
  }
}

.qa-result-status {
  margin: 0 0 12px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #0f766e;
}

.qa-result-status[data-grounded='false'] {
  color: #b45309;
}

.summary-result {
  display: grid;
  gap: 12px;
}

.summary-points {
  margin: 0;
  padding-left: 18px;
  color: #334155;
  line-height: 1.7;
}

.study-block {
  display: grid;
  gap: 8px;
  padding-top: 4px;
  border-top: 1px solid #e2e8f0;
}

.study-block h4,
.study-block p {
  margin: 0;
}

.source-link {
  border: 0;
  padding: 0;
  background: transparent;
  color: #0369a1;
  font: inherit;
  cursor: pointer;
}

.document-card {
  cursor: pointer;
  transition:
    transform 0.2s ease,
    box-shadow 0.2s ease,
    border-color 0.2s ease;
}

.document-card:hover,
.search-result-card:hover {
  transform: translateY(-2px);
  border-color: #7dd3fc;
  box-shadow: 0 18px 42px rgba(14, 165, 233, 0.12);
}

.search-result-card__header,
.document-card__header,
.detail-header {
  display: flex;
  justify-content: space-between;
  gap: 20px;
}

.search-result-card__header {
  margin-bottom: 10px;
}

.search-score {
  font-size: 12px;
  font-weight: 600;
  color: #0369a1;
}

.search-location span {
  margin: 0 6px;
}

.document-card__header {
  margin-bottom: 18px;
}

.document-card__header h3 {
  margin: 0 0 6px;
  font-size: 20px;
}

.document-card__header p {
  margin: 0;
  color: #64748b;
  word-break: break-all;
}

.document-card__failure {
  margin-top: 12px;
}

.loading-shell,
.empty-shell {
  min-height: 420px;
  display: grid;
  place-items: center;
}

.table-shell {
  min-height: 520px;
}

.status-pill {
  align-self: flex-start;
  padding: 6px 12px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #0f172a;
  font-size: 12px;
  font-weight: 600;
}

.status-pill[data-status='completed'] {
  background: #dcfce7;
  color: #166534;
}

.status-pill[data-status='processing'] {
  background: #fef3c7;
  color: #92400e;
}

.status-pill[data-status='failed'] {
  background: #fee2e2;
  color: #b91c1c;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin: 0;
}

.meta-grid dt,
.detail-grid span {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 6px;
}

.meta-grid dd,
.detail-grid strong {
  margin: 0;
  font-weight: 600;
}

.detail-panel {
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.detail-section h3 {
  margin: 0 0 10px;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.detail-grid > div,
.tag-list,
.section-list,
.excerpt {
  border-radius: 18px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
}

.detail-grid > div {
  padding: 14px;
}

.section-hint,
.section-list,
.tag-list {
  margin-top: 12px;
}

.tag-list,
.section-list {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  padding: 14px;
}

.section-chip {
  padding: 8px 12px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1d4ed8;
  font-size: 13px;
  font-weight: 600;
}

.section-chip--active {
  background: #0f766e;
  color: #ecfeff;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.22);
}

.excerpt {
  margin: 0;
  padding: 16px;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: 'Cascadia Code', 'Fira Code', monospace;
  line-height: 1.6;
}

.error-hint {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}

.detail-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  flex-wrap: wrap;
}

@media (max-width: 1100px) {
  .dashboard {
    grid-template-columns: 1fr;
  }

  .sidebar,
  .content {
    padding: 24px;
  }

  .content-header,
  .content-actions,
  .search-shell__header,
  .search-controls {
    flex-direction: column;
    align-items: stretch;
  }

  .meta-grid,
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
