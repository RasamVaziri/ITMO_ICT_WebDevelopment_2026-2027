<template>
  <div class="card" style="max-width: 520px; margin: 2.5rem auto">
    <div class="card-header">
      <h2>Вход в справочную систему</h2>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <form @submit.prevent="submit">
      <div class="field" style="margin-bottom: 0.75rem">
        <label>Логин</label>
        <input v-model.trim="username" required placeholder="operator" />
      </div>
      <div class="field" style="margin-bottom: 1rem">
        <label>Пароль</label>
        <input v-model="password" type="password" required />
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center">
        <button type="submit" :disabled="loading">
          {{ loading ? 'Вход...' : 'Войти по токену (Djoser)' }}
        </button>
        <RouterLink to="/register">Регистрация нового аккаунта</RouterLink>
      </div>
    </form>

    <hr style="margin: 1.2rem 0; border: none; border-top: 1px solid #e2e8f0" />
    <div class="muted" style="margin-bottom: 0.5rem">Быстрая подстановка демо-ролей (`seed_press`):</div>
    <div class="actions-cell">
      <button type="button" class="secondary sm" @click="fillDemo('operator')">Оператор</button>
      <button type="button" class="secondary sm" @click="fillDemo('editor_sokolov')">Редактор</button>
      <button type="button" class="secondary sm" @click="fillDemo('print_neva')">Типография</button>
      <button type="button" class="secondary sm" @click="fillDemo('post_190000')">Почта №190000</button>
      <button type="button" class="secondary sm" @click="fillDemo('reader')">Читатель</button>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { formatApiError } from '../api/http'

const auth = useAuthStore()
const router = useRouter()

const username = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

function fillDemo(uname) {
  username.value = uname
  password.value = ['K3340', 'Press', '2026!'].join('-')
}

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    router.push({ name: 'newspapers' })
  } catch (err) {
    error.value = formatApiError(err)
  } finally {
    loading.value = false
  }
}
</script>
