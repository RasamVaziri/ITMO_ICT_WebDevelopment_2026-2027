<template>
  <div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <!-- Сводный отчёт о работе типографий за период -->
    <div class="card">
      <div class="card-header">
        <h2>Сводный отчёт о работе типографий с почтовыми отделениями</h2>
      </div>
      <form class="form-row" @submit.prevent="fetchReport">
        <div class="field" style="max-width: 200px">
          <label>Дата с</label>
          <input v-model="reportParams.date_from" type="date" />
        </div>
        <div class="field" style="max-width: 200px">
          <label>Дата по</label>
          <input v-model="reportParams.date_to" type="date" />
        </div>
        <button type="submit">Сформировать отчёт</button>
      </form>

      <div v-if="reportData">
        <div class="grid-3" style="margin-bottom: 1rem">
          <div class="stat-card">
            <div class="muted">Типографий в отчёте</div>
            <div class="stat-value">{{ reportData.city_totals.printing_houses_count }}</div>
          </div>
          <div class="stat-card">
            <div class="muted">Наименований газет</div>
            <div class="stat-value">{{ reportData.city_totals.distinct_newspapers_count }}</div>
          </div>
          <div class="stat-card">
            <div class="muted">Общий объём по городу</div>
            <div class="stat-value">{{ reportData.city_totals.total_copies }} экз.</div>
          </div>
        </div>

        <div v-for="ph in reportData.printing_houses" :key="ph.printing_house_id" class="stat-card" style="margin-bottom: 0.85rem">
          <h3 style="margin-top:0">
            {{ ph.printing_house_name }} ({{ ph.address }}) — всего {{ ph.total_copies }} экз., газет: {{ ph.distinct_newspapers_count }}
          </h3>
          <table>
            <thead>
              <tr>
                <th>Почтовое отделение</th>
                <th>Адрес отделения</th>
                <th>Газета</th>
                <th>Количество экз.</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, idx) in ph.by_post_office" :key="idx">
                <td>№ {{ row.post_office_number }}</td>
                <td>{{ row.post_office_address }}</td>
                <td>{{ row.newspaper_title }}</td>
                <td><strong>{{ row.copies }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 5 регламентированных аналитических запросов варианта 6 -->
    <div class="card">
      <h2>Регламентированные аналитические запросы (Вариант 6)</h2>

      <!-- Запрос 1 -->
      <div class="stat-card" style="margin-bottom: 0.9rem">
        <strong>1. По каким адресам печатаются газеты данного наименования?</strong>
        <form class="form-row" style="margin-top:0.5rem" @submit.prevent="runQ1">
          <div class="field"><input v-model.trim="q1Title" placeholder="Невский вестник" required /></div>
          <button type="submit" class="secondary">Найти адреса</button>
        </form>
        <ul v-if="q1Res.length">
          <li v-for="(r, i) in q1Res" :key="i">
            «{{ r.newspaper__title }}» → <strong>{{ r.printing_house__name }}</strong>, {{ r.printing_house__address }} ({{ r.circulation }} экз.)
          </li>
        </ul>
      </div>

      <!-- Запрос 2 -->
      <div class="stat-card" style="margin-bottom: 0.9rem">
        <strong>2. Фамилия редактора газеты, которая печатается в указанной типографии самым большим тиражом</strong>
        <form class="form-row" style="margin-top:0.5rem" @submit.prevent="runQ2">
          <div class="field"><input v-model.trim="q2Ph" placeholder="Печатный двор Нева" required /></div>
          <button type="submit" class="secondary">Определить редактора</button>
        </form>
        <p v-if="q2Res">
          Типография «{{ q2Res.printing_house_name }}»: газета <strong>«{{ q2Res.newspaper_title }}»</strong>
          ({{ q2Res.circulation }} экз.) — главный редактор <strong>{{ q2Res.editor_full_name }}</strong>.
        </p>
      </div>

      <!-- Запрос 3 -->
      <div class="stat-card" style="margin-bottom: 0.9rem">
        <strong>3. На какие почтовые отделения (адреса) поступает газета с ценой больше указанной?</strong>
        <form class="form-row" style="margin-top:0.5rem" @submit.prevent="runQ3">
          <div class="field"><input v-model="q3Price" type="number" step="0.01" placeholder="80" required /></div>
          <button type="submit" class="secondary">Показать отделения</button>
        </form>
        <ul v-if="q3Res.length">
          <li v-for="(r, i) in q3Res" :key="i">
            ПО № {{ r.post_office__number }} ({{ r.post_office__address }}) — «{{ r.newspaper__title }}» по {{ r.newspaper__price }} ₽ ({{ r.total_quantity }} экз.)
          </li>
        </ul>
      </div>

      <!-- Запрос 4 -->
      <div class="stat-card" style="margin-bottom: 0.9rem">
        <strong>4. Какие газеты и куда (номер почты) поступают в количестве меньше заданного?</strong>
        <form class="form-row" style="margin-top:0.5rem" @submit.prevent="runQ4">
          <div class="field"><input v-model.number="q4Limit" type="number" min="1" placeholder="250" required /></div>
          <button type="submit" class="secondary">Найти малые поставки</button>
        </form>
        <ul v-if="q4Res.length">
          <li v-for="(r, i) in q4Res" :key="i">
            «{{ r.newspaper__title }}» → ПО № {{ r.post_office__number }} ({{ r.total_quantity }} экз.)
          </li>
        </ul>
      </div>

      <!-- Запрос 5 -->
      <div class="stat-card">
        <strong>5. Куда поступает данная газета, печатающаяся по данному адресу?</strong>
        <form class="form-row" style="margin-top:0.5rem" @submit.prevent="runQ5">
          <div class="field"><input v-model.trim="q5Np" placeholder="Невский вестник" required /></div>
          <div class="field"><input v-model.trim="q5Addr" placeholder="Чкаловский" required /></div>
          <button type="submit" class="secondary">Проверить маршруты</button>
        </form>
        <ul v-if="q5Res.length">
          <li v-for="(r, i) in q5Res" :key="i">
            ПО № {{ r.post_office__number }} ({{ r.post_office__address }}) — {{ r.quantity }} экз. из «{{ r.printing_house__name }}»
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import http, { formatApiError } from '../api/http'

const error = ref('')
const reportParams = reactive({ date_from: '2026-11-01', date_to: '2026-12-31' })
const reportData = ref(null)

const q1Title = ref('Невский вестник')
const q1Res = ref([])
const q2Ph = ref('Печатный двор Нева')
const q2Res = ref(null)
const q3Price = ref('80')
const q3Res = ref([])
const q4Limit = ref(250)
const q4Res = ref([])
const q5Np = ref('Невский вестник')
const q5Addr = ref('Чкаловский')
const q5Res = ref([])

async function fetchReport() {
  error.value = ''
  try {
    const { data } = await http.get('/api/reports/printing-houses/', { params: { ...reportParams } })
    reportData.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function runQ1() {
  error.value = ''
  try {
    const { data } = await http.get('/api/queries/printing-addresses/', { params: { title: q1Title.value } })
    q1Res.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function runQ2() {
  error.value = ''
  try {
    const { data } = await http.get('/api/queries/top-editor/', { params: { printing_house: q2Ph.value } })
    q2Res.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function runQ3() {
  error.value = ''
  try {
    const { data } = await http.get('/api/queries/post-offices-by-price/', { params: { price_gt: q3Price.value } })
    q3Res.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function runQ4() {
  error.value = ''
  try {
    const { data } = await http.get('/api/queries/small-deliveries/', { params: { less_than: q4Limit.value } })
    q4Res.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

async function runQ5() {
  error.value = ''
  try {
    const { data } = await http.get('/api/queries/destinations/', {
      params: { newspaper: q5Np.value, address: q5Addr.value }
    })
    q5Res.value = data
  } catch (err) {
    error.value = formatApiError(err)
  }
}

onMounted(fetchReport)
</script>
