<template>
  <div class="card" style="max-width: 580px; margin: 2rem auto">
    <div class="card-header">
      <h2>Регистрация пользователя (Djoser)</h2>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <form @submit.prevent="submit">
      <div class="grid-2">
        <div class="field">
          <label>Логин *</label>
          <input v-model.trim="form.username" required />
        </div>
        <div class="field">
          <label>Email *</label>
          <input v-model.trim="form.email" type="email" required />
        </div>
        <div class="field">
          <label>Фамилия</label>
          <input v-model.trim="form.last_name" />
        </div>
        <div class="field">
          <label>Имя</label>
          <input v-model.trim="form.first_name" />
        </div>
        <div class="field">
          <label>Отчество</label>
          <input v-model.trim="form.patronymic" />
        </div>
        <div class="field">
          <label>Телефон</label>
          <input v-model.trim="form.phone" placeholder="+7 (812) 000-00-00" />
        </div>
      </div>
      <div class="field" style="margin-top: 0.75rem; margin-bottom: 1rem">
        <label>Пароль (не менее 8 символов) *</label>
        <input v-model="form.password" type="password" minlength="8" required />
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center">
        <button type="submit" :disabled="loading">
          {{ loading ? 'Создание...' : 'Зарегистрироваться' }}
        </button>
        <RouterLink to="/login">Уже есть аккаунт? Войти</RouterLink>
      </div>
    </form>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { formatApiError } from '../api/http'

const auth = useAuthStore()
const router = useRouter()
const error = ref('')
const loading = ref(false)

const form = reactive({
  username: '',
  email: '',
  last_name: '',
  first_name: '',
  patronymic: '',
  phone: '',
  password: ''
})

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.register({ ...form })
    router.push({ name: 'newspapers' })
  } catch (err) {
    error.value = formatApiError(err)
  } finally {
    loading.value = false
  }
}
</script>
