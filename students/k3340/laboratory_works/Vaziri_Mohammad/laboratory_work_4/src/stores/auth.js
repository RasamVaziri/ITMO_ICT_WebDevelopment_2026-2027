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
    checked: false,
    token: localStorage.getItem('press_token') || '',
    user: JSON.parse(localStorage.getItem('press_user') || 'null')
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    isOperator: (state) => Boolean(state.user && (state.user.role === 'operator' || state.user.is_staff || state.user.is_superuser)),
    role() {
      return this.isOperator ? 'operator' : (this.user?.role || 'viewer')
    },
    canSeeShipments() {
      return this.isOperator || (this.isPrinting && !!this.user?.printing_house) ||
        (this.isPostal && !!this.user?.post_office)
    },
    isEditor: (state) => state.user?.role === 'editor',
    isPrinting: (state) => state.user?.role === 'printing',
    isPostal: (state) => state.user?.role === 'postal',
    roleLabel() {
      return ROLE_LABELS[this.role] || 'Пользователь'
    }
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
      this.checked = true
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
        this.checked = false
        this.user = null
        localStorage.removeItem('press_token')
        localStorage.removeItem('press_user')
      }
    }
  }
})
