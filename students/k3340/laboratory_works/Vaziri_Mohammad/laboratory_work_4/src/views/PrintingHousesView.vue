<template>
  <div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>

    <div class="card">
      <div class="card-header">
        <h2>Типографии города и перераспределение при закрытии</h2>
      </div>

      <form v-if="auth.isOperator" class="form-row" id="HouseForm" @submit.prevent="createPrintingHouse">
        <div class="field"><label>Название типографии</label><input v-model.trim="form.name" required /></div>
        <div class="field"><label>Адрес</label><input v-model.trim="form.address" required /></div>
        <div class="field"><label>Телефон</label><input v-model.trim="form.phone" /></div>
        <button type="submit">{{ editHouseId ? 'Сохранить изменения' : 'Открыть типографию' }}</button>
        <button type="button" class="secondary" v-if="editHouseId" @click="resetHouse">Отмена</button>
      </form>

      <table>
        <thead>
          <tr>
            <th>Название</th>
            <th>Адрес</th>
            <th>Телефон</th>
            <th>Статус</th>
            <th>Текущий тираж</th>
            <th v-if="auth.isOperator">Управление</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="ph in printingHouses" :key="ph.id">
            <td><strong>{{ ph.name }}</strong></td>
            <td>{{ ph.address }}</td>
            <td>{{ ph.phone || '—' }}</td>
            <td>
              <span :class="['badge', ph.status === 'active' ? 'badge-active' : 'badge-closed']">
                {{ ph.status === 'active' ? 'Работает' : `Закрыта (${ph.closed_at})` }}
              </span>
            </td>
            <td>{{ ph.active_circulation }} экз.</td>
            <td v-if="auth.isOperator">
              <button class="secondary sm" @click="editHouse(ph)">Изменить</button>
              <button
                v-if="ph.status === 'active'"
                class="danger sm"
                @click="openCloseModal(ph)"
              >
                Закрыть и перенести тиражи
              </button>
              <span v-else class="muted">Архив</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="closeTarget" class="modal-backdrop" @click.self="closeTarget = null">
      <div class="modal">
        <div class="card-header">
          <h3>Закрытие типографии «{{ closeTarget.name }}»</h3>
          <button class="secondary sm" @click="closeTarget = null">Отмена</button>
        </div>
        <p class="muted">
          Переносим все маршруты и неотправленные заказы, включая просроченные. Отгруженные и полученные поставки не изменяются.
        </p>
        <form @submit.prevent="confirmClose">
          <div class="field" style="margin-bottom: 0.9rem">
            <label>Дата закрытия</label>
            <input v-model="closeDate" type="date" required />
          </div>
          <div v-if="affectedNewspapers.length" style="margin-bottom: 1rem">
            <strong>Целевая типография для каждой печатаемой здесь газеты (необязательно):</strong>
            <div v-for="np in affectedNewspapers" :key="np.id" class="form-row" style="margin-top: 0.5rem">
              <div class="field">
                <label>{{ np.title }}</label>
                <select v-model="targetMap[np.id]">
                  <option value="">Автоматический выбор по правилу загрузки</option>
                  <option v-for="cand in otherActiveHouses" :key="cand.id" :value="cand.id">
                    {{ cand.name }} ({{ cand.address }})
                  </option>
                </select>
              </div>
            </div>
          </div>
          <p v-if="error" class="alert alert-error">{{ error }}</p>
          <p v-if="!otherActiveHouses.length" class="alert alert-error">Нельзя закрыть последнюю типографию.</p>
          <button :disabled="!otherActiveHouses.length" type="submit" class="danger">Подтвердить закрытие типографии</button>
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
const printingHouses = ref([])
const distributions = ref([])
const error = ref('')
const notice = ref('')

const editHouseId = ref(null)
function editHouse(row) {
  editHouseId.value = row.id
  Object.assign(form, { name: row.name, address: row.address, phone: row.phone })
  document.getElementById('HouseForm')?.scrollIntoView({block: 'center'})
}
function resetHouse() {
  editHouseId.value = null
  Object.assign(form, {name: '', address: '', phone: ''})
}
const form = reactive({ name: '', address: '', phone: '' })
const closeTarget = ref(null)
const closeDate = ref(new Date().toISOString().slice(0, 10))
const targetMap = reactive({})

const otherActiveHouses = computed(() =>
  printingHouses.value.filter((p) => p.status === 'active' && p.id !== closeTarget.value?.id)
)

const affectedNewspapers = computed(() => {
  if (!closeTarget.value) return []
  const map = new Map()
  for (const d of distributions.value) {
    if (d.printing_house === closeTarget.value.id) {
      map.set(d.newspaper, { id: d.newspaper, title: d.newspaper_title })
    }
  }
  return Array.from(map.values())
})

async function loadAll() {
  error.value = ''
  try {
    const [phRes, distRes] = await Promise.all([
      http.get('/api/printing-houses/'),
      http.get('/api/distribution/')
    ])
    printingHouses.value = phRes.data
    const plans = auth.isOperator ? (await http.get('/api/shipments/')).data.filter(s => s.status === 'planned') : []
    distributions.value = [...distRes.data, ...plans.map(s => ({ ...s, newspaper: s.newspaper_id }))]
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function createPrintingHouse() {
  error.value = ''
  notice.value = ''
  try {
    if (editHouseId.value) await http.patch('/api/printing-houses/' + editHouseId.value + '/', { ...form })
    else await http.post('/api/printing-houses/', { ...form })
    notice.value = editHouseId.value ? 'Изменения сохранены.' : 'Типография добавлена.'
    resetHouse()
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

function openCloseModal(ph) {
  error.value = ''
  closeTarget.value = ph
  Object.keys(targetMap).forEach((k) => delete targetMap[k])
  affectedNewspapers.value.forEach(p => { targetMap[p.id] = '' })
}

async function confirmClose() {
  error.value = ''
  notice.value = ''
  const targets = {}
  for (const [npId, targetPh] of Object.entries(targetMap)) {
    if (targetPh) targets[npId] = Number(targetPh)
  }
  try {
    const { data } = await http.post(`/api/printing-houses/${closeTarget.value.id}/close/`, {
      closed_at: closeDate.value,
      targets
    })
    closeTarget.value = null
    notice.value = `Типография «${data.name}» закрыта. Перенесено строк схемы: ${data.transferred_distribution_rows}, плановых поставок: ${data.transferred_planned_shipments}.`
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

onMounted(loadAll)
</script>
