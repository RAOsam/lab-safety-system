<template>
  <div class="flex h-screen overflow-hidden">
    <aside class="w-64 bg-white shadow-lg flex flex-col flex-shrink-0">
      <div class="p-6 border-b border-slate-100">
        <div class="flex items-center gap-3">
          <div class="w-10 h-10 bg-[#2c3e50] rounded-lg flex items-center justify-center text-white">
            <i class="fas fa-flask text-lg"></i>
          </div>
          <div>
            <h1 class="font-bold text-slate-800 text-lg">实验室安全</h1>
            <p class="text-xs text-slate-500">智能问答系统</p>
          </div>
        </div>
      </div>
      <nav class="flex-1 py-4 overflow-y-auto">
        <div class="px-4 mb-2 text-xs font-semibold text-slate-400 uppercase">核心功能</div>
        <router-link to="/" class="sidebar-item flex items-center gap-3 px-6 py-3 text-sm font-medium text-slate-600" :class="{ active: $route.path === '/' }">
          <i class="fas fa-comments w-5"></i><span>安全问答</span>
        </router-link>
        <router-link to="/image" class="sidebar-item flex items-center gap-3 px-6 py-3 text-sm font-medium text-slate-600" :class="{ active: $route.path === '/image' }">
          <i class="fas fa-camera w-5"></i><span>图像识别</span>
        </router-link>
        <router-link to="/inspection" class="sidebar-item flex items-center gap-3 px-6 py-3 text-sm font-medium text-slate-600" :class="{ active: $route.path === '/inspection' }">
          <i class="fas fa-clipboard-check w-5"></i><span>检查管理</span>
        </router-link>
        <div class="px-4 mt-6 mb-2 text-xs font-semibold text-slate-400 uppercase" v-if="isAdmin">系统管理</div>
        <router-link to="/users" v-if="isAdmin" class="sidebar-item flex items-center gap-3 px-6 py-3 text-sm font-medium text-slate-600" :class="{ active: $route.path === '/users' }">
          <i class="fas fa-users w-5"></i><span>用户管理</span>
        </router-link>
      </nav>
      <div class="p-4 border-t border-slate-100">
        <div class="flex items-center gap-3 px-2" v-if="currentUser">
          <div class="w-8 h-8 rounded-full bg-[#2c3e50] flex items-center justify-center text-white text-sm">{{ currentUser.username.charAt(0).toUpperCase() }}</div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium text-slate-700 truncate">{{ currentUser.username }}</p>
            <p class="text-xs text-slate-500">{{ currentUser.role === 'admin' ? '管理员' : '用户' }}</p>
          </div>
          <button @click="handleLogout" class="text-xs text-red-500 hover:underline">退出</button>
        </div>
        <router-link to="/login" class="flex items-center gap-3 px-2 hover:bg-gray-50 rounded-lg transition" v-else>
          <div class="w-8 h-8 rounded-full bg-slate-200 flex items-center justify-center text-slate-600"><i class="fas fa-user text-sm"></i></div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium text-slate-700 truncate">未登录</p>
            <p class="text-xs text-slate-500">点击登录</p>
          </div>
          <i class="fas fa-chevron-right text-xs text-slate-400"></i>
        </router-link>
      </div>
    </aside>
    <main class="flex-1 flex flex-col overflow-hidden">
      <header class="bg-white shadow-sm px-8 py-4 flex-shrink-0">
        <div class="flex justify-between items-center">
          <div>
            <h2 class="text-2xl font-bold text-slate-800">{{ pageTitle }}</h2>
            <p class="text-sm text-slate-500 mt-1">{{ pageDesc }}</p>
          </div>
          <div 
            class="time-display"
            @click="toggleTimeDisplay"
            :class="{ 'show-date': showDate }"
          >
            <div class="time-icon">
              <i :class="showDate ? 'fas fa-calendar-alt' : 'fas fa-clock'"></i>
            </div>
            <div class="time-content">
              <span class="time-value" v-if="!showDate">{{ currentTime }}</span>
              <span class="date-value" v-else>{{ currentDate }}</span>
            </div>
            <div class="time-toggle">
              <i class="fas fa-exchange-alt text-xs"></i>
            </div>
          </div>
        </div>
      </header>
      <div class="flex-1 overflow-y-auto p-8">
        <router-view />
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'

const router = useRouter()
const route = useRoute()
const currentUser = ref(null)

// 时间显示相关
const currentTime = ref('')
const currentDate = ref('')
const showDate = ref(false) // 切换显示日期还是时间
let timeInterval = null

// 更新时间
const updateTime = () => {
  const now = new Date()
  const hours = String(now.getHours()).padStart(2, '0')
  const minutes = String(now.getMinutes()).padStart(2, '0')
  const seconds = String(now.getSeconds()).padStart(2, '0')
  currentTime.value = `${hours}:${minutes}:${seconds}`
  
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  const weekday = weekdays[now.getDay()]
  currentDate.value = `${year}/${month}/${day} 周${weekday}`
}

// 切换显示
const toggleTimeDisplay = () => {
  showDate.value = !showDate.value
}

const pageTitles = {
  '/': ['安全问答', '实验室安全知识智能问答'],
  '/image': ['图像识别', '上传照片自动识别隐患'],
  '/inspection': ['检查管理', '记录和管理安全隐患'],
  '/users': ['用户管理', '管理系统用户'],
  '/login': ['登录', '登录系统'],
  '/register': ['注册', '创建新账户']
}
const pageTitle = computed(() => (pageTitles[route.path] || ['实验室安全系统', ''])[0])
const pageDesc = computed(() => (pageTitles[route.path] || ['', '安全第一，预防为主'])[1])
const isAdmin = computed(() => currentUser.value?.role === 'admin')

const loadUser = () => {
  const u = localStorage.getItem('lab_user')
  const t = localStorage.getItem('lab_token')
  if (u && t) {
    try { currentUser.value = JSON.parse(u) } catch (e) { clearAuth() }
  }
}
const clearAuth = () => {
  localStorage.removeItem('lab_user')
  localStorage.removeItem('lab_token')
  currentUser.value = null
}
const handleLogout = () => {
  clearAuth()
  router.push('/')
  ElMessage.success('已退出登录')
}

onMounted(() => {
  loadUser()
  updateTime()
  timeInterval = setInterval(updateTime, 1000)
})

// 路由变化时重新加载用户状态（登录/登出后更新侧边栏）
watch(() => route.path, () => {
  loadUser()
})
</script>

<style scoped>
.sidebar-item:hover,
.sidebar-item.active {
  background: rgba(44, 62, 80, 0.1);
  color: #2c3e50;
  border-right: 3px solid #2c3e50;
}

/* 时间显示样式 */
.time-display {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 16px;
  background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  user-select: none;
}

.time-display:hover {
  background: linear-gradient(135deg, #f1f5f9 0%, #e2e8f0 100%);
  border-color: #cbd5e1;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
}

.time-display:active {
  transform: translateY(0);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.time-icon {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #2c3e50 0%, #374151 100%);
  border-radius: 8px;
  color: white;
  font-size: 14px;
  transition: all 0.3s ease;
}

.time-display:hover .time-icon {
  transform: scale(1.05);
  box-shadow: 0 2px 8px rgba(44, 62, 80, 0.3);
}

.time-content {
  display: flex;
  flex-direction: column;
  min-width: 80px;
}

.time-value {
  font-size: 18px;
  font-weight: 700;
  color: #1e293b;
  letter-spacing: 1px;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}

.date-value {
  font-size: 13px;
  font-weight: 500;
  color: #475569;
  line-height: 1.2;
}

.time-toggle {
  color: #94a3b8;
  font-size: 10px;
  opacity: 0;
  transform: translateX(-5px);
  transition: all 0.3s ease;
}

.time-display:hover .time-toggle {
  opacity: 1;
  transform: translateX(0);
}

/* 动画效果 */
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.time-value::after {
  content: '';
  display: inline-block;
  width: 2px;
  height: 16px;
  background: #2c3e50;
  margin-left: 2px;
  vertical-align: middle;
  animation: pulse 1s ease-in-out infinite;
}
</style>