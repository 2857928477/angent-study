import { defineStore } from 'pinia'

type AuthUser = {
  id: number
  email: string
  is_admin: boolean
}

type Workspace = {
  id: number
  name: string
  owner_user_id: number
}

export const useSessionStore = defineStore('session', {
  state: () => ({
    accessToken: '',
    user: null as AuthUser | null,
    currentWorkspace: null as Workspace | null,
  }),
})
