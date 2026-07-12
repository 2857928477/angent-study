<template>
  <div class="login-shell">
    <section class="hero">
      <p class="eyebrow">Learning Assistant Agent</p>
      <h1>学习助手Agent</h1>
      <p class="summary">上传、解析、检索、回溯来源，一条链路跑通学习资料入库。</p>
    </section>
    <el-card class="panel">
      <el-tabs v-model="mode">
        <el-tab-pane label="登录" name="login" />
        <el-tab-pane label="注册" name="register" />
      </el-tabs>
      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <el-form-item label="邮箱">
          <el-input v-model="form.email" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" show-password />
        </el-form-item>
        <p v-if="authErrorMessage" class="error-message">{{ authErrorMessage }}</p>
        <el-button type="primary" native-type="submit" :loading="loading" block>
          {{ mode === 'login' ? '登录' : '注册并进入' }}
        </el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { useSessionStore } from '../stores/session'

const router = useRouter()
const session = useSessionStore()
const mode = ref<'login' | 'register'>('login')
const loading = ref(false)
const authErrorMessage = ref('')
const form = reactive({
  email: 'admin@example.com',
  password: 'Password123!',
})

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

async function submit() {
  if (loading.value) return
  loading.value = true
  authErrorMessage.value = ''
  try {
    const url = mode.value === 'login' ? '/auth/login' : '/auth/register'
    const { data } = await api.post(url, form)
    session.accessToken = data.access_token
    session.user = data.user
    session.currentWorkspace = data.current_workspace
    await router.push('/app')
  } catch (error) {
    authErrorMessage.value = extractErrorMessage(error, '登录失败，请确认后端服务已启动。')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-shell {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1.2fr 0.8fr;
  background:
    radial-gradient(circle at top left, rgba(56, 189, 248, 0.18), transparent 28%),
    linear-gradient(135deg, #07111f, #0f172a 50%, #1e293b);
  color: white;
  padding: 48px;
  gap: 32px;
}

.hero {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 12px;
}

.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.2em;
  color: #7dd3fc;
  margin: 0;
}

.hero h1 {
  font-size: 64px;
  line-height: 1;
  margin: 0;
}

.summary {
  max-width: 520px;
  font-size: 20px;
  opacity: 0.9;
  margin: 0;
}

.panel {
  align-self: center;
}

.error-message {
  color: #ef4444;
  margin: 0 0 16px;
}

@media (max-width: 900px) {
  .login-shell {
    grid-template-columns: 1fr;
    padding: 24px;
  }

  .hero h1 {
    font-size: 44px;
  }
}
</style>
