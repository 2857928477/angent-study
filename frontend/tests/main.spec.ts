import { ElDialog } from 'element-plus'
import { expect, test, vi } from 'vitest'

const appStub = vi.hoisted(() => {
  const app = {
    component: vi.fn(),
    mount: vi.fn(),
    use: vi.fn(),
  }
  app.use.mockReturnValue(app)
  return app
})

vi.mock('vue', () => ({
  createApp: vi.fn(() => appStub),
}))
vi.mock('../src/App.vue', () => ({ default: {} }))
vi.mock('../src/router', () => ({ router: {} }))

await import('../src/main')

test('registers the dialog component used by workspace management', () => {
  expect(appStub.component).toHaveBeenCalledWith(ElDialog.name, ElDialog)
})
