<template>
  <div>
    <header class="topbar">
      <div class="brand">Пресса СПб</div>
      <nav v-if="auth.isAuthenticated" class="nav-links">
        <RouterLink to="/newspapers">Газеты и выпуски</RouterLink>
        <RouterLink to="/printing-houses">Типографии</RouterLink>
        <RouterLink to="/distribution">Почта и распределение</RouterLink>
        <RouterLink v-if="auth.canSeeShipments" to="/shipments">Поставки</RouterLink>
        <RouterLink to="/analytics">Запросы и отчёт</RouterLink>
        <RouterLink to="/profile">Профиль</RouterLink>
      </nav>
      <div class="user-box">
        <template v-if="auth.isAuthenticated">
          <span>
            <strong>{{ auth.user?.username }}</strong>
            <span class="badge badge-role" style="margin-left: 6px">{{ auth.roleLabel }}</span>
          </span>
          <span v-if="auth.user?.printing_house_name" class="muted" style="color:#cbd5e1">
            ({{ auth.user.printing_house_name }})
          </span>
          <span v-if="auth.user?.post_office_number" class="muted" style="color:#cbd5e1">
            (ПО №{{ auth.user.post_office_number }})
          </span>
          <button class="secondary sm" @click="handleLogout">Выйти</button>
        </template>
        <template v-else>
          <RouterLink to="/login" style="color:#fff; text-decoration:none; margin-right:10px">Вход</RouterLink>
          <RouterLink to="/register" style="color:#93c5fd; text-decoration:none">Регистрация</RouterLink>
        </template>
      </div>
    </header>

    <main class="container">
      <RouterView />
    </main>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from './stores/auth'

const auth = useAuthStore()
const router = useRouter()

async function handleLogout() {
  await auth.logout()
  router.push({ name: 'login' })
}
</script>
