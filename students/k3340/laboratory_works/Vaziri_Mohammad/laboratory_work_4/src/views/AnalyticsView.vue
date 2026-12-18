<template>
  <section class="card tabular">
    <h2>Отчёт по типографиям</h2>
    <p class="muted">Период определяется по дате выпуска, включая обе границы. Без дат показано всё время.</p>
    <form class="form-row" @submit.prevent="loadReport">
      <label class="field">С <input v-model="range.date_from" type="date"></label>
      <label class="field">По <input v-model="range.date_to" type="date"></label>
      <button>Сформировать отчёт</button>
      <button type="button" class="secondary" @click="allTime">За всё время</button>
    </form>
    <p class="alert alert-error" v-if="error">{{ error }}</p>
    <template v-if="report">
      <h3>{{ report.date_from || 'Начало учёта' }} — {{ report.date_to || 'Последний выпуск' }}</h3>
      <p>Типографий — {{ totals.printing_houses_count }} · Изданий — {{ totals.distinct_newspapers_count }} ·
        Общий тираж — {{ totals.total_copies }} экз.</p>
      <p>В плане — {{ totals.planned }} · В пути — {{ totals.shipped }} · Получено — {{ totals.received }} ·
        <strong>Всего отправлено — {{ totals.dispatched }} экз.</strong></p>
      <p class="muted">Общий тираж включает план. Всего отправлено = в пути + получено.</p>
      <article v-for="ph in report.printing_houses" :key="ph.printing_house_id" class="stat-card">
        <h3>{{ ph.printing_house_name }} · {{ ph.total_copies }} экз.</h3>
        <p>{{ ph.address }} · {{ ph.status === 'closed' ? 'Закрыта' : 'Работает' }} · Изданий — {{ ph.distinct_newspapers_count }}</p>
        <p v-if="!ph.total_copies" class="muted">За этот период поставок нет.</p>
        <template v-else>
          <table v-for="group in groups" :key="group.key">
            <caption>{{ group.label }}</caption>
            <thead><tr><th v-if="group.office">Отделение</th><th>Издание</th><th>Всего</th>
              <th>В плане</th><th>В пути</th><th>Получено</th><th>Отправлено</th></tr></thead>
            <tbody><tr v-for="row in ph[group.key]" :key="row.newspaper_id + '-' + row.post_office_number">
              <td v-if="group.office">№ {{ row.post_office_number }} · {{ row.post_office_address }}</td>
              <td>{{ row.newspaper_title }} ({{ row.index }})</td>
              <td><strong>{{ row.copies }}</strong></td><td>{{ row.planned }}</td><td>{{ row.shipped }}</td>
              <td>{{ row.received }}</td><td>{{ row.dispatched }}</td>
            </tr></tbody>
          </table>
        </template>
      </article>
    </template>
  </section>
  <section class="card">
    <h2>Аналитические запросы</h2>
    <article v-for="(q,i) in queries" :key="q.url" class="stat-card">
      <h3>{{ i + 1 }}. {{ q.title }}</h3>
      <p class="muted" v-if="i===1">При равенстве тиражей выбирается первое название по алфавиту, затем меньший ID.</p>
      <form class="form-row" @submit.prevent="run(q)">
        <label class="field" v-for="field in q.fields" :key="field.key">{{ field.label }}
          <select v-if="field.choices" v-model="q.params[field.key]" required>
            <option disabled value="">Выберите из списка</option>
            <option v-for="o in field.choices" :key="o.id" :value="o.id">{{ o.label }}</option>
          </select>
          <input v-else v-model.trim="q.params[field.key]" :type="field.type || 'text'" :step="field.step" :min="field.min" required>
        </label>
        <button class="secondary">{{ q.button }}</button>
      </form>
      <p v-if="q.error" class="alert alert-error">{{ q.error }}</p>
      <p v-else-if="q.rows && !q.rows.length" class="muted">По заданным условиям записей нет.</p>
      <table v-else-if="q.rows">
        <thead><tr><th v-for="label in q.columns" :key="label">{{ label }}</th></tr></thead>
        <tbody><tr v-for="(row,n) in q.rows" :key="n">
          <td v-for="(_,key) in q.columns" :key="key">{{ row[key] }}</td>
        </tr></tbody>
      </table>
    </article>
  </section>
</template>

<script setup>
import { computed, reactive, ref, onMounted } from 'vue'
import http, { formatApiError } from '../api/http'
const report = ref(null)
const totals = computed(() => report.value?.city_totals)
const range = reactive({date_from:'', date_to:''})
const error = ref('')
const groups = [
  {key:'by_newspaper', label:'Тираж по изданиям'},
  {key:'by_post_office', label:'Поставки по отделениям', office:true}
]
const houses = ref([]), papers = ref([])
const queries = reactive([
  {title:'Где печатается газета?', url:'printing-addresses', button:'Найти адреса',
    fields:[{key:'title',label:'Название или часть названия'}], params:{title:''},
    columns:{newspaper__title:'Газета',newspaper__index:'Индекс',printing_house__name:'Типография',printing_house__address:'Адрес',circulation:'Тираж'}},
  {title:'Кто редактирует газету с наибольшим тиражом?', url:'top-editor', button:'Определить редактора',
    fields:[{key:'printing_house',label:'Типография',choices:houses}], params:{printing_house:''},
    columns:{printing_house_name:'Типография',newspaper_title:'Газета',circulation:'Тираж',editor_last_name:'Фамилия редактора'}},
  {title:'В какие отделения поступают газеты дороже указанной цены?', url:'post-offices-by-price',button:'Показать отделения',
    fields:[{key:'price_gt',type:'number',min:0,step:0.01,label:'Текущая цена выше, ₽'}],params:{price_gt:80},
    columns:{post_office__number:'Отделение',post_office__address:'Адрес',newspaper__title:'Газета',newspaper__price:'Цена, ₽',total_quantity:'Экз.'}},
  {title:'Какие газеты поступают в отделение в количестве меньше заданного?', url:'small-deliveries',button:'Найти малые поставки',
    fields:[{key:'less_than',type:'number',min:1,step:1,label:'Меньше, экз.'}],params:{less_than:250},
    columns:{newspaper__title:'Газета',post_office__number:'Отделение',total_quantity:'Всего из всех типографий'}},
  {title:'Куда направляется газета, напечатанная по этому адресу?',url:'destinations',button:'Проверить маршруты',
    fields:[{key:'newspaper',label:'Газета',choices:papers},{key:'address',label:'Адрес типографии или его часть'}],
    params:{newspaper:'',address:''},
    columns:{newspaper__title:'Газета',printing_house__address:'Адрес печати',post_office__number:'Отделение',post_office__address:'Адрес доставки',quantity:'Экз.'}}
])
async function loadReport() {
  report.value = null
  error.value = ''
  try { report.value = (await http.get('/api/reports/printing-houses/', {params:{...range}})).data }
  catch (err) { error.value = formatApiError(err) }
}
function allTime() {
  range.date_from = range.date_to = ''
  loadReport()
}
async function run(q) {
  q.rows = null
  q.error = ''
  try {
    const {data} = await http.get('/api/queries/' + q.url + '/', {params:{...q.params}})
    q.rows = Array.isArray(data) ? data : [data]
  } catch (err) { q.error = formatApiError(err) }
}
onMounted(async () => {
  await loadReport()
  try {
    houses.value = (await http.get('/api/printing-houses/')).data.map(h => ({id:h.id,label:h.name+' · '+h.address}))
    papers.value = (await http.get('/api/newspapers/')).data.map(n => ({id:n.id,label:n.title+' · '+n.index}))
  } catch (err) { error.value = formatApiError(err) }
})
</script>

<style scoped>
.stat-card { margin-bottom: 1rem }
caption { font-weight: 650; text-align: left; margin: .7rem 0; color: var(--success) }
h3 { margin: 0 0 .65rem }
</style>
