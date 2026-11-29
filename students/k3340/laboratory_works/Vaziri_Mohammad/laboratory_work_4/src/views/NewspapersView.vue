<template>
  <div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>

    <div class="card">
      <div class="card-header">
        <h2>Каталог газет и выпуск очередных номеров</h2>
        <input v-model.trim="search" placeholder="Поиск по названию или индексу..." style="max-width: 280px" />
      </div>

      <form v-if="auth.isOperator" class="form-row" @submit.prevent="createNewspaper">
        <div class="field">
          <label>Название газеты</label>
          <input v-model.trim="newNp.title" required />
        </div>
        <div class="field" style="max-width: 130px">
          <label>Индекс</label>
          <input v-model.trim="newNp.index" required placeholder="П4010" />
        </div>
        <div class="field" style="max-width: 130px">
          <label>Цена (₽)</label>
          <input v-model="newNp.price" type="number" step="0.01" min="0.01" required />
        </div>
        <div class="field" style="max-width: 170px">
          <label>Периодичность</label>
          <select v-model="newNp.periodicity">
            <option value="daily">Ежедневная</option>
            <option value="weekly">Еженедельная</option>
            <option value="monthly">Ежемесячная</option>
          </select>
        </div>
        <div class="field">
          <label>Главный редактор</label>
          <select v-model.number="newNp.editor" required>
            <option disabled value="">Выберите редактора</option>
            <option v-for="ed in editors" :key="ed.id" :value="ed.id">{{ ed.full_name }}</option>
          </select>
        </div>
        <button type="submit">Добавить газету</button>
      </form>

      <table>
        <thead>
          <tr>
            <th>Индекс</th>
            <th>Название</th>
            <th>Периодичность</th>
            <th>Текущая цена</th>
            <th>Главный редактор</th>
            <th>Тираж (действ.)</th>
            <th>Действия</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="np in filteredNewspapers" :key="np.id">
            <td><strong>{{ np.index }}</strong></td>
            <td>{{ np.title }}</td>
            <td>{{ PERIOD_LABELS[np.periodicity] || np.periodicity }}</td>
            <td>{{ np.price }} ₽</td>
            <td>{{ np.editor_name }}</td>
            <td>{{ np.total_circulation }} экз.</td>
            <td class="actions-cell">
              <button class="secondary sm" @click="openInfo(np.id)">Справка / Индекс</button>
              <button
                v-if="auth.isOperator || auth.isEditor"
                class="secondary sm"
                @click="openEdit(np)"
              >
                Изменить цену/индекс
              </button>
              <button
                v-if="auth.isOperator || auth.isEditor"
                class="success sm"
                @click="openIssueModal(np)"
              >
                Выпустить номер
              </button>
              <button v-if="auth.isOperator" class="danger sm" @click="removeNewspaper(np.id)">
                Удалить
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card">
      <div class="card-header">
        <h3>Редакторы изданий</h3>
      </div>
      <form v-if="auth.isOperator" class="form-row" @submit.prevent="createEditor">
        <div class="field"><label>Фамилия</label><input v-model.trim="newEd.last_name" required /></div>
        <div class="field"><label>Имя</label><input v-model.trim="newEd.first_name" required /></div>
        <div class="field"><label>Отчество</label><input v-model.trim="newEd.patronymic" /></div>
        <div class="field"><label>Телефон</label><input v-model.trim="newEd.phone" /></div>
        <button type="submit">Добавить редактора</button>
      </form>
      <table>
        <thead>
          <tr>
            <th>ФИО редактора</th>
            <th>Телефон</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="ed in editors" :key="ed.id">
            <td>{{ ed.full_name }}</td>
            <td>{{ ed.phone || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Модальное окно справки об издании и истории смены индекса -->
    <div v-if="infoData" class="modal-backdrop" @click.self="infoData = null">
      <div class="modal">
        <div class="card-header">
          <h3>Справка: «{{ infoData.title }}»</h3>
          <button class="secondary sm" @click="infoData = null">Закрыть</button>
        </div>
        <p>
          <strong>Текущий индекс:</strong> {{ infoData.index }} ·
          <strong>Цена:</strong> {{ infoData.current_price }} ₽ ·
          <strong>Периодичность:</strong> {{ infoData.periodicity_display }} ·
          <strong>Тираж:</strong> {{ infoData.total_circulation }} экз.
        </p>
        <p><strong>Главный редактор:</strong> {{ infoData.editor?.full_name }}</p>
        <p v-if="infoData.latest_issue">
          <strong>Последний выпуск:</strong> № {{ infoData.latest_issue.number }} от
          {{ infoData.latest_issue.release_date }} (цена выпуска {{ infoData.latest_issue.price }} ₽)
        </p>
        <h4>Журнал смены индексов издания</h4>
        <table v-if="infoData.index_history?.length">
          <thead>
            <tr>
              <th>Старый индекс</th>
              <th>Новый индекс</th>
              <th>Дата изменения</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="ch in infoData.index_history" :key="ch.id">
              <td>{{ ch.old_index }}</td>
              <td>{{ ch.new_index }}</td>
              <td>{{ new Date(ch.changed_at).toLocaleString('ru-RU') }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted">Индекс данного издания ещё не менялся.</p>
      </div>
    </div>

    <!-- Модальное окно изменения цены / индекса -->
    <div v-if="editTarget" class="modal-backdrop" @click.self="editTarget = null">
      <div class="modal">
        <div class="card-header">
          <h3>Изменение издания «{{ editTarget.title }}»</h3>
          <button class="secondary sm" @click="editTarget = null">Отмена</button>
        </div>
        <form @submit.prevent="saveEdit">
          <div class="form-row">
            <div class="field">
              <label>Новый индекс (смена автоматически пишется в журнал)</label>
              <input v-model.trim="editForm.index" required />
            </div>
            <div class="field">
              <label>Текущая цена (₽)</label>
              <input v-model="editForm.price" type="number" step="0.01" min="0.01" required />
            </div>
          </div>
          <button type="submit">Сохранить изменения</button>
        </form>
      </div>
    </div>

    <!-- Модальное окно выпуска очередного номера -->
    <div v-if="issueTarget" class="modal-backdrop" @click.self="issueTarget = null">
      <div class="modal">
        <div class="card-header">
          <h3>Выпуск очередного номера «{{ issueTarget.title }}»</h3>
          <button class="secondary sm" @click="issueTarget = null">Отмена</button>
        </div>
        <p class="muted">
          Система автоматически присвоит следующий порядковый номер, зафиксирует текущую цену
          ({{ issueTarget.price }} ₽) и сформирует плановые поставки по действующей схеме распределения.
        </p>
        <form @submit.prevent="submitIssue">
          <div class="field" style="margin-bottom: 1rem">
            <label>Дата выхода выпуска</label>
            <input v-model="issueDate" type="date" required />
          </div>
          <button type="submit" class="success">Зарегистрировать выпуск и создать поставки</button>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import http, { formatApiError } from '../api/http'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const PERIOD_LABELS = {
  daily: 'Ежедневная',
  weekly: 'Еженедельная',
  monthly: 'Ежемесячная'
}

const newspapers = ref([])
const editors = ref([])
const search = ref('')
const error = ref('')
const notice = ref('')

const infoData = ref(null)
const editTarget = ref(null)
const editForm = reactive({ index: '', price: '' })
const issueTarget = ref(null)
const issueDate = ref(new Date().toISOString().slice(0, 10))

const newNp = reactive({
  title: '',
  index: '',
  price: '75.00',
  periodicity: 'weekly',
  editor: ''
})

const newEd = reactive({
  last_name: '',
  first_name: '',
  patronymic: '',
  phone: ''
})

const filteredNewspapers = computed(() => {
  const q = search.value.toLowerCase()
  if (!q) return newspapers.value
  return newspapers.value.filter(
    (n) => n.title.toLowerCase().includes(q) || n.index.toLowerCase().includes(q)
  )
})

async function loadAll() {
  error.value = ''
  try {
    const [npRes, edRes] = await Promise.all([
      http.get('/api/newspapers/'),
      http.get('/api/editors/')
    ])
    newspapers.value = npRes.data
    editors.value = edRes.data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function createNewspaper() {
  error.value = ''
  notice.value = ''
  try {
    await http.post('/api/newspapers/', { ...newNp })
    newNp.title = ''
    newNp.index = ''
    notice.value = 'Газета успешно добавлена в каталог.'
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function removeNewspaper(id) {
  error.value = ''
  try {
    await http.delete(`/api/newspapers/${id}/`)
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function createEditor() {
  error.value = ''
  try {
    await http.post('/api/editors/', { ...newEd })
    newEd.last_name = ''
    newEd.first_name = ''
    newEd.patronymic = ''
    newEd.phone = ''
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function openInfo(id) {
  error.value = ''
  try {
    const { data } = await http.get(`/api/newspapers/${id}/info/`)
    infoData.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

function openEdit(np) {
  editTarget.value = np
  editForm.index = np.index
  editForm.price = np.price
}

async function saveEdit() {
  error.value = ''
  notice.value = ''
  try {
    await http.patch(`/api/newspapers/${editTarget.value.id}/`, {
      index: editForm.index,
      price: editForm.price
    })
    editTarget.value = null
    notice.value = 'Параметры издания обновлены.'
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

function openIssueModal(np) {
  issueTarget.value = np
  issueDate.value = new Date().toISOString().slice(0, 10)
}

async function submitIssue() {
  error.value = ''
  notice.value = ''
  try {
    const { data } = await http.post('/api/issues/', {
      newspaper: issueTarget.value.id,
      release_date: issueDate.value
    })
    issueTarget.value = null
    notice.value = `Выпущен № ${data.number} («${data.newspaper_title}»), автоматически создано поставок: ${data.shipments_count}.`
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

onMounted(loadAll)
</script>
