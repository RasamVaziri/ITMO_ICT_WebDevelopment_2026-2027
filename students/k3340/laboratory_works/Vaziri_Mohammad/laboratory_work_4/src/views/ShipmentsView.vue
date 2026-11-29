<template>
  <div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>

    <div class="card">
      <div class="card-header">
        <h2>Журнал поставок выпусков газет</h2>
        <select v-model="statusFilter" style="max-width: 220px">
          <option value="">Все статусы</option>
          <option value="planned">Запланирована</option>
          <option value="shipped">Отгружена</option>
          <option value="received">Получена</option>
        </select>
      </div>

      <table>
        <thead>
          <tr>
            <th>Газета и выпуск</th>
            <th>Дата выхода</th>
            <th>Типография</th>
            <th>Отделение</th>
            <th>Экз.</th>
            <th>Статус</th>
            <th>Операция</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="sh in filteredShipments" :key="sh.id">
            <td><strong>{{ sh.newspaper_title }}</strong> · № {{ sh.issue_number }}</td>
            <td>{{ sh.release_date }}</td>
            <td>{{ sh.printing_house_name }}</td>
            <td>ПО № {{ sh.post_office_number }}</td>
            <td>{{ sh.quantity }}</td>
            <td>
              <span :class="['badge', `badge-${sh.status}`]">
                {{ STATUS_LABELS[sh.status] || sh.status }}
              </span>
            </td>
            <td class="actions-cell">
              <button
                v-if="sh.status === 'planned' && (auth.isOperator || auth.isPrinting)"
                class="sm"
                @click="markShipped(sh.id)"
              >
                Отгрузить тираж
              </button>
              <button
                v-if="sh.status === 'shipped' && (auth.isOperator || auth.isPostal)"
                class="success sm"
                @click="markReceived(sh.id)"
              >
                Подтвердить получение
              </button>
              <span
                v-if="sh.status === 'received'"
                class="muted"
              >
                Доставлено {{ sh.received_at ? new Date(sh.received_at).toLocaleDateString('ru-RU') : '' }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import http, { formatApiError } from '../api/http'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const shipments = ref([])
const statusFilter = ref('')
const error = ref('')
const notice = ref('')

const STATUS_LABELS = {
  planned: 'Запланирована',
  shipped: 'Отгружена',
  received: 'Получена'
}

const filteredShipments = computed(() => {
  if (!statusFilter.value) return shipments.value
  return shipments.value.filter((s) => s.status === statusFilter.value)
})

async function loadShipments() {
  error.value = ''
  try {
    const { data } = await http.get('/api/shipments/')
    shipments.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function markShipped(id) {
  error.value = ''
  notice.value = ''
  try {
    await http.post(`/api/shipments/${id}/ship/`)
    notice.value = 'Отгрузка из типографии зафиксирована.'
    await loadShipments()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function markReceived(id) {
  error.value = ''
  notice.value = ''
  try {
    await http.post(`/api/shipments/${id}/receive/`)
    notice.value = 'Получение партии в почтовом отделении подтверждено.'
    await loadShipments()
  } catch (err) {
    error.value = formatApiError(err)
  }
}

onMounted(loadShipments)
</script>
