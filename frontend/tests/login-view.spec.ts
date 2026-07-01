import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount } from '@vue/test-utils'
import LoginView from '../src/views/LoginView.vue'

test('renders login call to action', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div />' } }],
  })
  await router.push('/')
  await router.isReady()

  const wrapper = mount(LoginView, {
    global: {
      plugins: [createPinia(), router],
      stubs: {
        'router-link': true,
        'router-view': true,
        'el-card': true,
        'el-tabs': true,
        'el-tab-pane': true,
        'el-form': true,
        'el-form-item': true,
        'el-input': true,
        'el-button': true,
      },
    },
  })

  expect(wrapper.text()).toContain('学习助手Agent')
})
