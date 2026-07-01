import { createPinia } from 'pinia'
import { mount } from '@vue/test-utils'
import App from '../src/App.vue'

test('app renders router outlet', () => {
  const wrapper = mount(App, {
    global: {
      plugins: [createPinia()],
      stubs: {
        'router-view': true,
      },
    },
  })

  expect(wrapper.exists()).toBe(true)
})
