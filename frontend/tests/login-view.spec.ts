import { createPinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, expect, test, vi } from 'vitest'

import LoginView from '../src/views/LoginView.vue'
import { api } from '../src/api'

vi.mock('../src/api', () => ({
  api: {
    post: vi.fn(),
  },
}))

const mockedApi = vi.mocked(api, true)

async function mountLoginView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', component: LoginView },
      { path: '/app', component: { template: '<div>dashboard</div>' } },
    ],
  })
  await router.push('/login')
  await router.isReady()

  return mount(LoginView, {
    global: {
      plugins: [createPinia(), router],
      stubs: {
        'el-card': { template: '<div><slot /></div>' },
        'el-tabs': { template: '<div><slot /></div>' },
        'el-tab-pane': { template: '<div />', props: ['label', 'name'] },
        'el-form': {
          template: '<form @submit.prevent="$emit(\'submit\', $event)"><slot /></form>',
          emits: ['submit'],
        },
        'el-form-item': { template: '<label><slot /></label>' },
        'el-input': {
          props: ['modelValue', 'type'],
          emits: ['update:modelValue'],
          template:
            '<input :type="type || \'text\'" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        'el-button': {
          props: ['nativeType', 'loading'],
          template: '<button :type="nativeType || \'button\'" @click="$emit(\'click\')"><slot /></button>',
          emits: ['click'],
        },
      },
    },
  })
}

beforeEach(() => {
  mockedApi.post.mockReset()
})

test('renders login call to action', async () => {
  const wrapper = await mountLoginView()

  expect(wrapper.text()).toContain('学习助手Agent')
})

test('shows a visible error when login fails', async () => {
  mockedApi.post.mockRejectedValueOnce({
    response: {
      data: {
        detail: 'Invalid credentials',
      },
    },
  })

  const wrapper = await mountLoginView()

  await wrapper.find('form').trigger('submit')
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledTimes(1)
  expect(mockedApi.post).toHaveBeenCalledWith('/auth/login', {
    email: 'admin@example.com',
    password: 'Password123!',
  })
  expect(wrapper.text()).toContain('Invalid credentials')
})
