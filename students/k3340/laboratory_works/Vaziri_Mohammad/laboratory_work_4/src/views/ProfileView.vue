<template>
  <section class="card">
    <h2>Профиль · {{ auth.user.username }}</h2>
    <p>{{ auth.roleLabel }}
      <span v-if="auth.user.printing_house_name"> · {{ auth.user.printing_house_name }}</span>
      <span v-if="auth.user.post_office_number"> · Отделение № {{ auth.user.post_office_number }}</span>
    </p>
    <p class="muted">Роль и место работы назначает администратор.</p>
    <form @submit.prevent="saveContacts">
      <div class="form-row">
        <label class="field" v-for="[key,label] in fields" :key="key">{{ label }}
          <input v-model.trim="contacts[key]" :type="key === 'email' ? 'email' : 'text'" :name="key">
        </label>
      </div>
      <button :disabled="busy">Сохранить контакты</button>
    </form>
  </section>
  <p v-if="message" role="status" :class="['alert', failed ? 'alert-error' : 'alert-ok']">{{ message }}</p>
  <section class="card">
    <h3>Учётные данные</h3>
    <TabGroup @change="reset">
      <TabList class="form-row">
        <Tab v-for="kind in kinds" :key="kind.key" as="template" v-slot="{selected}">
          <button :class="{secondary: !selected}">{{ kind.label }}</button>
        </Tab>
      </TabList>
      <TabPanels>
        <TabPanel v-for="kind in kinds" :key="kind.key">
          <form @submit.prevent="change(kind.key)">
            <div class="form-row">
              <label class="field">Текущий пароль
                <input v-model="current" type="password" autocomplete="current-password" required>
              </label>
              <label class="field">{{ kind.prompt }}
                <input v-model="next" :type="kind.type" :minlength="kind.min" :autocomplete="kind.auto" required>
              </label>
              <label v-if="kind.key === 'password'" class="field">Повторите новый пароль
                <input v-model="repeat" type="password" autocomplete="new-password" required>
              </label>
            </div>
            <button :disabled="busy">{{ kind.label }}</button>
          </form>
        </TabPanel>
      </TabPanels>
    </TabGroup>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { TabGroup, TabList, Tab, TabPanels, TabPanel } from '@headlessui/vue'
import { useAuthStore } from '../stores/auth'
import http, { formatApiError } from '../api/http'

const auth = useAuthStore()
const fields = [['last_name','Фамилия'], ['first_name','Имя'], ['patronymic','Отчество'], ['phone','Телефон'], ['email','Электронная почта']]
const contacts = reactive(Object.fromEntries(fields.map(([key]) => [key, auth.user[key] || ''])))
const kinds = [
  {key:'username', label:'Изменить логин', prompt:'Новый логин', type:'text', min:1, auto:'username'},
  {key:'password', label:'Изменить пароль', prompt:'Новый пароль', type:'password', min:8, auto:'new-password'}
]
const current = ref(''), next = ref(''), repeat = ref('')
const failed = ref(false), busy = ref(false), message = ref('')

function reset() {
  current.value = next.value = repeat.value = message.value = ''
}

async function submit(operation, success) {
  if (busy.value) return
  busy.value = true
  failed.value = false
  message.value = ''
  try {
    await operation()
    await auth.fetchMe()
    reset()
    message.value = success
  } catch (err) {
    failed.value = true
    message.value = formatApiError(err)
  } finally {
    busy.value = false
  }
}

function saveContacts() {
  return submit(() => http.patch('/auth/users/me/', contacts), 'Контакты сохранены.')
}

function change(key) {
  if (key === 'password' && next.value !== repeat.value) {
    failed.value = true
    message.value = 'Пароли не совпадают.'
    return
  }
  const payload = {current_password: current.value, ['new_' + key]: next.value}
  return submit(() => http.post('/auth/users/set_' + key + '/', payload),
                key === 'password' ? 'Пароль изменён.' : 'Логин изменён.')
}
</script>
