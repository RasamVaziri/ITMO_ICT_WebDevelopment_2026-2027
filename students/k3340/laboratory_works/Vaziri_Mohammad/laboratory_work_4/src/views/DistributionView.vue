<template>
  <div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>

    <div class="card">
      <div class="card-header">
        <h2>Почтовые отделения Санкт-Петербурга</h2>
      </div>
      <form v-if="auth.isOperator" class="form-row" id="OfficeForm" @submit.prevent="createPostOffice">
        <div class="field" style="max-width: 160px">
          <label>Номер отделения</label>
          <input v-model.number="poForm.number" type="number" min="1" required placeholder="197022" />
        </div>
        <div class="field">
          <label>Адрес</label>
          <input v-model.trim="poForm.address" required />
        </div>
        <div class="field" style="max-width: 220px">
          <label>Телефон</label>
          <input v-model.trim="poForm.phone" />
        </div>
        <button type="submit">{{ editOfficeId ? 'Сохранить изменения' : 'Добавить отделение' }}</button>
        <button type="button" class="secondary" v-if="editOfficeId" @click="resetOffice">Отмена</button>
      </form>

      <table>
        <thead>
          <tr>
            <th>№ отделения</th>
            <th>Адрес</th>
            <th>Телефон</th>
            <th>Суммарная потребность</th><th v-if="auth.isOperator">Действия</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="po in postOffices" :key="po.id">
            <td><strong>№ {{ po.number }}</strong></td>
            <td>{{ po.address }}</td>
            <td>{{ po.phone || '—' }}</td>
            <td>{{ po.total_demand }} экз. / выпуск</td>
            <td v-if="auth.isOperator"><button class="secondary sm" @click="editOffice(po)">Изменить</button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card">
      <div class="card-header">
        <h2>Схема распределения тиражей по отделениям</h2>
      </div>

      <form v-if="auth.isOperator" class="form-row" id="RouteForm" @submit.prevent="createDistribution">
        <div class="field">
          <label>Газета</label>
          <select v-model.number="distForm.newspaper" required>
            <option disabled value="">Выберите газету</option>
            <option v-for="np in newspapers" :key="np.id" :value="np.id">{{ np.title }}</option>
          </select>
        </div>
        <div class="field">
          <label>Действующая типография</label>
          <select v-model.number="distForm.printing_house" required>
            <option disabled value="">Выберите типографию</option>
            <option v-for="ph in activePrintingHouses" :key="ph.id" :value="ph.id">{{ ph.name }}</option>
          </select>
        </div>
        <div class="field">
          <label>Почтовое отделение</label>
          <select v-model.number="distForm.post_office" required>
            <option disabled value="">Выберите ПО</option>
            <option v-for="po in postOffices" :key="po.id" :value="po.id">№ {{ po.number }} ({{ po.address }})</option>
          </select>
        </div>
        <div class="field" style="max-width: 150px">
          <label>Количество (экз.)</label>
          <input v-model.number="distForm.quantity" type="number" min="1" required />
        </div>
        <button type="submit">{{ editRouteId ? 'Сохранить изменения' : 'Добавить строку' }}</button>
        <button type="button" class="secondary" v-if="editRouteId" @click="resetRoute">Отмена</button>
      </form>

      <table>
        <thead>
          <tr>
            <th>Газета</th>
            <th>Типография</th>
            <th>Почтовое отделение</th>
            <th>Экземпляров на выпуск</th>
            <th v-if="auth.isOperator">Действия</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in distributions" :key="d.id">
            <td>{{ d.newspaper_title }}</td>
            <td>{{ d.printing_house_name }}</td>
            <td>№ {{ d.post_office_number }}</td>
            <td><strong>{{ d.quantity }} экз.</strong></td>
            <td v-if="auth.isOperator">
              <button class="secondary sm" @click="editRoute(d)">Изменить</button>
              <button class="danger sm" @click="removeDistribution(d.id)">Удалить</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import http, { formatApiError } from '../api/http'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const postOffices = ref([])
const distributions = ref([])
const newspapers = ref([])
const printingHouses = ref([])
const error = ref('')
const notice = ref('')

const editOfficeId = ref(null)
function editOffice(row) {
  editOfficeId.value = row.id
  Object.assign(poForm, { number: row.number, address: row.address, phone: row.phone })
  document.getElementById('OfficeForm')?.scrollIntoView({block: 'center'})
}
function resetOffice() {
  editOfficeId.value = null
  Object.assign(poForm, {number: '', address: '', phone: ''})
}
const poForm = reactive({ number: '', address: '', phone: '' })
const editRouteId = ref(null)
function editRoute(row) {
  editRouteId.value = row.id
  Object.assign(distForm, { newspaper: row.newspaper, printing_house: row.printing_house, post_office: row.post_office, quantity: row.quantity })
  document.getElementById('RouteForm')?.scrollIntoView({block: 'center'})
}
function resetRoute() {
  editRouteId.value = null
  Object.assign(distForm, {newspaper: '', printing_house: '', post_office: '', quantity: 150})
}
const distForm = reactive({ newspaper: '', printing_house: '', post_office: '', quantity: 150 })

const activePrintingHouses = computed(() =>
  printingHouses.value.filter((p) => p.status === 'active')
)

async function loadAll() {
  error.value = ''
  try {
    const [poRes, distRes, npRes, phRes] = await Promise.all([
      http.get('/api/post-offices/'),
      http.get('/api/distribution/'),
      http.get('/api/newspapers/'),
      http.get('/api/printing-houses/')
    ])
    postOffices.value = poRes.data
    distributions.value = distRes.data
    newspapers.value = npRes.data
    printingHouses.value = phRes.data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function createPostOffice() {
  error.value = ''
  try {
    if (editOfficeId.value) await http.patch('/api/post-offices/' + editOfficeId.value + '/', { ...poForm })
    else await http.post('/api/post-offices/', { ...poForm })
    notice.value = editOfficeId.value ? 'Изменения сохранены.' : 'Отделение добавлено.'
    resetOffice()
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function createDistribution() {
  error.value = ''
  try {
    if (editRouteId.value) await http.patch('/api/distribution/' + editRouteId.value + '/', { ...distForm })
    else await http.post('/api/distribution/', { ...distForm })
    notice.value = editRouteId.value ? 'Изменения сохранены.' : 'Маршрут добавлен.'
    resetRoute()
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function removeDistribution(id) {
  if (!window.confirm('Удалить строку распределения?')) return
  if (editRouteId.value === id) resetRoute()
  error.value = ''
  try {
    await http.delete(`/api/distribution/${id}/`)
    await loadAll()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

onMounted(loadAll)
</script>
