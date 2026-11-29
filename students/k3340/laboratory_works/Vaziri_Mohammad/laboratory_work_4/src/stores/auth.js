import { defineStore } from 'pinia'
import http from '../api/http'

const ROLE_LABELS = {
  operator: 'Оператор системы',
  editor: 'Главный редактор',
  printing: 'Сотрудник типографии',
  postal: 'Сотрудник почты',
  viewer: 'Читатель'
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('press_token') || '',
    user: JSON.parse(localStorage.getItem('press_user') || 'null')
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    role: (state) => state.user?.role || 'viewer',
    isOperator: (state) => state.user?.role === 'operator',
    isEditor: (state) => state.user?.role === 'editor',
    isPrinting: (state) => state.user?.role === 'printing',
    isPostal: (state) => state.user?.role === 'postal',
    roleLabel: (state) => ROLE_LABELS[state.user?.role] || 'Пользователь'
  },
  actions: {
    async login(username, password) {
      const { data } = await http.post('/auth/token/login/', { username, password })
      this.token = data.auth_token
      localStorage.setItem('press_token', this.token)
      await this.fetchMe()
    },
    async register(payload) {
      await http.post('/auth/users/', payload)
      await this.login(payload.username, payload.password)
    },
    async fetchMe() {
      if (!this.token) return null
      const { data } = await http.get('/auth/users/me/')
      this.user = data
      localStorage.setItem('press_user', JSON.stringify(data))
      return data
    },
    async logout() {
      try {
        if (this.token) {
          await http.post('/auth/token/logout/')
        }
      } catch (_) {
        // Игнорируем ошибку, если токен уже отозван
      } finally {
        this.token = ''
        this.user = null
        localStorage.removeItem('press_token')
        localStorage.removeItem('press_user')
      }
    }
  }
})
