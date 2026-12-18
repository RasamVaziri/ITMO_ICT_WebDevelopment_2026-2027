import { createRouter, createWebHistory, createWebHashHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import ProfileView from '../views/ProfileView.vue'
import LoginView from '../views/LoginView.vue'
import RegisterView from '../views/RegisterView.vue'
import NewspapersView from '../views/NewspapersView.vue'
import PrintingHousesView from '../views/PrintingHousesView.vue'
import DistributionView from '../views/DistributionView.vue'
import ShipmentsView from '../views/ShipmentsView.vue'
import AnalyticsView from '../views/AnalyticsView.vue'

const routes = [
  { path: '/', redirect: '/newspapers' },
  { path: '/profile', name: 'profile', component: ProfileView, meta: { requiresAuth: true } },
  { path: '/login', name: 'login', component: LoginView, meta: { guestOnly: true } },
  { path: '/register', name: 'register', component: RegisterView, meta: { guestOnly: true } },
  { path: '/newspapers', name: 'newspapers', component: NewspapersView, meta: { requiresAuth: true } },
  { path: '/printing-houses', name: 'printing-houses', component: PrintingHousesView, meta: { requiresAuth: true } },
  { path: '/distribution', name: 'distribution', component: DistributionView, meta: { requiresAuth: true } },
  { path: '/shipments', name: 'shipments', component: ShipmentsView, meta: { requiresAuth: true } },
  { path: '/analytics', name: 'analytics', component: AnalyticsView, meta: { requiresAuth: true } }
]

const router = createRouter({
  history: location.protocol === 'file:' ? createWebHashHistory() : createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (auth.token && (!auth.user || !auth.checked)) {
    try {
      await auth.fetchMe()
    } catch (_) {
      await auth.logout()
    }
  }
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'login' }
  }
  if (to.name === 'shipments' && !auth.canSeeShipments) return { name: 'newspapers' }
  if (to.meta.guestOnly && auth.isAuthenticated) {
    return { name: 'newspapers' }
  }
})

export default router
