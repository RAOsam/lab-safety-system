<template>
  <div class="image-inspect-container">
    <div class="image-inspect-content">
      <div class="inspect-header">
        <h1 class="inspect-title">图像隐患识别</h1>
        <p class="inspect-desc">上传实验室照片，自动识别安全隐患</p>
      </div>

      <div class="main-layout">
        <!-- 左侧上传区域 -->
        <div class="upload-section">
          <div 
            class="upload-area"
            :class="{ 'drag-over': isDragOver }"
            @dragover.prevent="handleDragOver"
            @dragleave.prevent="handleDragLeave"
            @drop.prevent="handleDrop"
            @click="selectImage"
          >
            <div v-if="!imagePreview" class="upload-placeholder">
              <div class="upload-icon">📷</div>
              <p class="upload-text">点击或拖拽图片到此处</p>
              <p class="upload-hint">支持 JPG、PNG 格式，最大 10MB</p>
            </div>
            <img v-else :src="imagePreview" class="preview-image" alt="上传的图片" />
          </div>

          <div class="upload-actions">
            <el-button 
              type="primary" 
              @click="analyzeImage" 
              :disabled="!imageFile || analyzing"
              :loading="analyzing"
              style="width: 100%"
            >
              开始识别
            </el-button>
            <el-button 
              @click="clearImage" 
              v-if="imageFile"
              style="width: 100%; margin-top: 8px"
            >
              重新上传
            </el-button>
          </div>

          <input 
            type="file" 
            ref="fileInput" 
            @change="handleFileChange" 
            accept="image/jpeg,image/png"
            style="display: none"
          />
        </div>

        
          <!-- 进度弹窗 - 精美卡片设计 -->
          <div v-if="progressVisible" class="progress-overlay">
            <div class="progress-card">
              <!-- 顶部装饰条 -->
              <div class="card-header"></div>
              
              <!-- 内容区域 -->
              <div class="card-body">
                <!-- 动画图标 -->
                <div class="progress-icon-wrapper">
                  <div class="progress-ring">
                    <svg viewBox="0 0 100 100" class="progress-svg">
                      <circle cx="50" cy="50" r="42" class="progress-ring-bg" />
                      <circle cx="50" cy="50" r="42" class="progress-ring-fill" 
                        :style="{ strokeDashoffset: 264 - (264 * progressPercent) / 100 }" />
                    </svg>
                    <div class="progress-icon-inner">{{ progressPercent < 100 ? '⏳' : '✅' }}</div>
                  </div>
                </div>
                
                <!-- 状态文字 -->
                <div class="progress-text">{{ progressText }}</div>
                
                <!-- 进度条 -->
                <div class="progress-bar-wrapper">
                  <div class="progress-bar-track">
                    <div class="progress-bar-fill" :style="{ width: progressPercent + '%' }"></div>
                  </div>
                  <span class="progress-percent">{{ progressPercent }}%</span>
                </div>
                
                <!-- 步骤指示 -->
                <div class="progress-steps">
                  <div class="step-item" :class="{ active: progressPercent >= 0 && progressPercent < 15, done: progressPercent >= 15 }">
                    <span class="step-dot"></span>
                    <span class="step-label">检测</span>
                  </div>
                  <div class="step-line" :class="{ done: progressPercent >= 15 }"></div>
                  <div class="step-item" :class="{ active: progressPercent >= 15 && progressPercent < 50, done: progressPercent >= 50 }">
                    <span class="step-dot"></span>
                    <span class="step-label">分析</span>
                  </div>
                  <div class="step-line" :class="{ done: progressPercent >= 50 }"></div>
                  <div class="step-item" :class="{ active: progressPercent >= 50 && progressPercent < 95, done: progressPercent >= 95 }">
                    <span class="step-dot"></span>
                    <span class="step-label">整理</span>
                  </div>
                </div>
                
                <div class="progress-tip">
                  <span class="tip-dot"></span>
                  正在处理中，请稍候...
                </div>
              </div>
            </div>
          </div>
        <!-- 右侧结果区域 -->
        <div class="result-section">
          <div v-if="!analysisResult" class="result-placeholder">
            <p class="placeholder-text">上传图片后点击"开始识别"</p>
          </div>
          <div v-else class="result-content">
            <h2 class="result-title">识别结果</h2>
            
            <!-- 安全隐患概览 -->
            <div v-if="analysisResult.has_hazard" class="hazard-alert">
              <span class="hazard-icon">⚠️</span>
              <span>发现安全隐患</span>
            </div>
            <div v-else class="safe-alert">
              <span class="safe-icon">✅</span>
              <span>未发现明显安全隐患</span>
            </div>

            <!-- 检测到的物体 -->
            <div v-if="analysisResult.detections && analysisResult.detections.length > 0" class="detections-section">
              <h3 class="section-title">检测到的物体</h3>
              <div class="detections-list">
                <div 
                  v-for="(item, index) in analysisResult.detections" 
                  :key="index" 
                  class="detection-item"
                >
                  <span class="detection-label">{{ item.class }}</span>
                  <span class="detection-confidence">置信度: {{ (item.confidence * 100).toFixed(1) }}%</span>
                </div>
              </div>
            </div>

            <!-- 安全隐患分析 -->
            <div v-if="analysisResult.hazards && analysisResult.hazards.length > 0" class="hazards-section">
              <h3 class="section-title">安全隐患分析</h3>
              <div class="hazards-list">
                <div 
                  v-for="(hazard, index) in analysisResult.hazards" 
                  :key="index" 
                  class="hazard-item"
                >
                  <span class="hazard-number">{{ index + 1 }}</span>
                  <span class="hazard-text">{{ hazard }}</span>
                </div>
              </div>
            </div>

            <!-- 处置建议 -->
            <div v-if="analysisResult.suggestions && analysisResult.suggestions.length > 0" class="suggestions-section">
              <h3 class="section-title">处置建议</h3>
              <div 
                v-for="(suggestion, index) in analysisResult.suggestions" 
                :key="index" 
                class="suggestion-item"
              >
                <div class="suggestion-header">
                  <span class="suggestion-icon">📋</span>
                  <span class="suggestion-title">{{ suggestion.hazard }}</span>
                </div>
                <div class="suggestion-content">{{ suggestion.advice }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onUnmounted } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'

const fileInput = ref(null)
const imageFile = ref(null)
const imagePreview = ref(null)
const isDragOver = ref(false)
const analyzing = ref(false)
const analysisResult = ref(null)
// 进度状态
const progressVisible = ref(false)
const progressPercent = ref(0)
const progressText = ref('')
const progressSteps = [
  { time: 0, text: '准备分析...', percent: 0 },
  { time: 2, text: '📷 正在加载图片...', percent: 5 },
  { time: 5, text: '🔍 YOLO 正在检测物体...', percent: 15 },
  { time: 10, text: '🧠 LLM 正在分析安全隐患...', percent: 30 },
  { time: 20, text: '🧠 LLM 正在生成处置建议...', percent: 50 },
  { time: 35, text: '📋 正在整理结果...', percent: 85 },
  { time: 40, text: '✅ 即将完成', percent: 95 }
]
let progressTimer = null
let progressStartTime = 0

const startProgress = () => {
  progressVisible.value = true
  progressPercent.value = 0
  progressText.value = progressSteps[0].text
  progressStartTime = Date.now()
  
  const updateProgress = () => {
    const elapsed = (Date.now() - progressStartTime) / 1000
    // 找到当前阶段
    let currentStep = progressSteps[0]
    for (let i = progressSteps.length - 1; i >= 0; i--) {
      if (elapsed >= progressSteps[i].time) {
        currentStep = progressSteps[i]
        break
      }
    }
    
    // 在当前阶段和下一阶段之间插值
    const stepIndex = progressSteps.findIndex(s => s.time === currentStep.time)
    const nextStep = progressSteps[Math.min(stepIndex + 1, progressSteps.length - 1)]
    
    if (nextStep && nextStep.time > currentStep.time) {
      const progress = (elapsed - currentStep.time) / (nextStep.time - currentStep.time)
      progressPercent.value = Math.round(Math.min(
        currentStep.percent + (nextStep.percent - currentStep.percent) * progress,
        99
      ))
      // 切换文字
      if (elapsed >= nextStep.time - 1) {
        progressText.value = nextStep.text
      } else {
        progressText.value = currentStep.text
      }
    } else {
      progressPercent.value = currentStep.percent
      progressText.value = currentStep.text
    }
    
    if (analyzing.value) {
      progressTimer = setTimeout(updateProgress, 200)
    }
  }
  
  updateProgress()
}

const stopProgress = () => {
  if (progressTimer) {
    clearTimeout(progressTimer)
    progressTimer = null
  }
  progressPercent.value = 100
  progressText.value = '✅ 分析完成'
  setTimeout(() => {
    progressVisible.value = false
  }, 800)
}

onUnmounted(() => {
  stopProgress()
})

const selectImage = () => {
  fileInput.value?.click()
}

const handleFileChange = (event) => {
  const file = event.target.files?.[0]
  if (file) {
    processFile(file)
  }
}

const handleDragOver = () => {
  isDragOver.value = true
}

const handleDragLeave = () => {
  isDragOver.value = false
}

const handleDrop = (event) => {
  isDragOver.value = false
  const file = event.dataTransfer.files?.[0]
  if (file) {
    processFile(file)
  }
}

const processFile = (file) => {
  if (!file.type.match('image.*')) {
    ElMessage.error('请上传图片文件')
    return
  }
  
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.error('图片大小不能超过 10MB')
    return
  }

  imageFile.value = file
  const reader = new FileReader()
  reader.onload = (e) => {
    imagePreview.value = e.target.result
  }
  reader.readAsDataURL(file)
  analysisResult.value = null
}

const analyzeImage = async () => {
  if (!imageFile.value) return

  analyzing.value = true
  analysisResult.value = null
  startProgress()

  try {
    const formData = new FormData()
    formData.append('file', imageFile.value)

    const res = await axios.post('/api/image/inspect', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      },
      timeout: 180000
    })

    analysisResult.value = res.data
    stopProgress()
    ElMessage.success('识别完成')
  } catch (error) {
    console.error('识别失败:', error)
    stopProgress()
    ElMessage.error('识别失败，请重试')
  } finally {
    analyzing.value = false
  }
}

const clearImage = () => {
  imageFile.value = null
  imagePreview.value = null
  analysisResult.value = null
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}
</script>

<style scoped>

.image-inspect-container {
  
  overflow-y: auto;
  padding: 20px 24px;
  background: #f5f7fa;
}

.image-inspect-content {
  max-width: 1400px;
  margin: 0 auto;
  min-height: 100%;
  display: flex;
  flex-direction: column;
}

.inspect-header {
  margin-bottom: 24px;
  flex-shrink: 0;
}

.inspect-title {
  font-size: 24px;
  font-weight: 600;
  color: #2c3e50;
  margin: 0 0 8px 0;
}

.inspect-desc {
  font-size: 14px;
  color: #666;
  margin: 0;
}

.main-layout {
  display: flex;
  gap: 24px;
  flex: 1;
  min-height: 500px;
}

.upload-section {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.upload-area {
  flex: 1;
  min-height: 400px;
  background: #fff;
  border: 2px dashed #e9ecef;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.3s ease;
  overflow: hidden;
}

.upload-area:hover {
  border-color: #2c3e50;
  background: #f9fafb;
}

.upload-area.drag-over {
  border-color: #2c3e50;
  background: #e8ecf1;
}

.upload-placeholder {
  text-align: center;
}

.upload-icon {
  font-size: 48px;
  margin-bottom: 16px;
}

.upload-text {
  font-size: 16px;
  color: #2c3e50;
  margin: 0 0 8px 0;
}

.upload-hint {
  font-size: 12px;
  color: #999;
  margin: 0;
}

.preview-image {
  max-width: 100%;
  max-height: 400px;
  object-fit: contain;
}

.upload-actions {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.result-section {
  flex: 1;
  min-width: 0;
  min-height: 400px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  border: 1px solid #e9ecef;
  padding: 24px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}




.dialog-progress {
  text-align: center;
  position: relative;
}

.dialog-progress::before {
  content: '';
  position: absolute;
  top: -12px;
  left: 50%;
  transform: translateX(-50%);
  width: 80px;
  height: 4px;
  background: linear-gradient(90deg, #409eff, #2979ff);
  border-radius: 2px;
}

/* 环形图标 */
.progress-icon-wrapper {
  display: flex;
  justify-content: center;
  margin-bottom: 20px;
}

.progress-ring {
  position: relative;
  width: 90px;
  height: 90px;
}

.progress-svg {
  transform: rotate(-90deg);
  width: 90px;
  height: 90px;
}

.progress-ring-bg {
  fill: none;
  stroke: #edf2f7;
  stroke-width: 6;
}

.progress-ring-fill {
  fill: none;
  stroke: #409eff;
  stroke-width: 6;
  stroke-linecap: round;
  stroke-dasharray: 264;
  stroke-dashoffset: 264;
  transition: stroke-dashoffset 0.5s ease;
}

.progress-icon-inner {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  font-size: 32px;
  animation: pulse 1.8s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { transform: translate(-50%, -50%) scale(1); }
  50% { transform: translate(-50%, -50%) scale(1.12); }
}

/* 状态文字 */
.progress-text {
  font-size: 17px;
  color: #1a1a2e;
  margin-bottom: 24px;
  font-weight: 600;
  letter-spacing: 0.5px;
}

/* 进度条 */
.progress-bar-wrapper {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 24px;
}

.progress-bar-track {
  flex: 1;
  height: 10px;
  background: #edf2f7;
  border-radius: 5px;
  overflow: hidden;
  border: 1px solid #e2e8f0;
}

.progress-bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #409eff, #337ecc);
  border-radius: 4px;
  transition: width 0.5s ease;
}

.progress-percent {
  font-size: 14px;
  font-weight: 700;
  color: #409eff;
  min-width: 36px;
  text-align: right;
}

/* 步骤指示器 */
.progress-steps {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 20px;
  gap: 0;
  padding: 12px 16px;
  background: #f8fafc;
  border: 1px solid #e8ecf1;
  border-radius: 10px;
}

.step-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.step-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #d1d5db;
  transition: all 0.4s ease;
}

.step-item.active .step-dot {
  background: #409eff;
  box-shadow: 0 0 0 4px rgba(64, 158, 255, 0.2);
  animation: dotPulse 1.5s ease-in-out infinite;
}

.step-item.done .step-dot {
  background: #67c23a;
  box-shadow: 0 0 0 4px rgba(103, 194, 58, 0.2);
}

@keyframes dotPulse {
  0%, 100% { box-shadow: 0 0 0 4px rgba(64, 158, 255, 0.2); }
  50% { box-shadow: 0 0 0 8px rgba(64, 158, 255, 0.1); }
}

.step-label {
  font-size: 11px;
  color: #909399;
  margin-top: 2px;
}

.step-item.active .step-label {
  color: #409eff;
  font-weight: 600;
}

.step-item.done .step-label {
  color: #67c23a;
}

.step-line {
  width: 40px;
  height: 2px;
  background: #e5e7eb;
  margin: 0 4px;
  margin-bottom: 18px;
  transition: background 0.4s ease;
}

.step-line.done {
  background: #67c23a;
}

/* 底部提示 */
.progress-tip {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-size: 12px;
  color: #909399;
}

.tip-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #409eff;
  animation: dotBlink 1.2s ease-in-out infinite;
}

@keyframes dotBlink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

.result-placeholder {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder-text {
  font-size: 14px;
  color: #999;
  margin: 0;
}

.result-content {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.result-title {
  font-size: 18px;
  font-weight: 600;
  color: #2c3e50;
  margin: 0 0 16px 0;
  padding-bottom: 12px;
  border-bottom: 1px solid #e9ecef;
}

.hazard-alert,
.safe-alert {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  border-radius: 6px;
  margin-bottom: 16px;
  font-size: 14px;
  font-weight: 600;
}

.hazard-alert {
  background: #fff5f5;
  border: 1px solid #fed7d7;
  color: #c53030;
}

.safe-alert {
  background: #f0fff4;
  border: 1px solid #c6f6d5;
  color: #276749;
}

.hazard-icon,
.safe-icon {
  font-size: 18px;
}

.detections-section,
.hazards-section,
.suggestions-section {
  margin-bottom: 20px;
}

.section-title {
  font-size: 15px;
  font-weight: 600;
  color: #2c3e50;
  margin: 0 0 12px 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #f0f0f0;
}

.detections-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detection-item {
  background: #f0f4ff;
  border: 1px solid #d0d9f0;
  border-radius: 4px;
  padding: 6px 12px;
  display: flex;
  gap: 8px;
  align-items: center;
}

.detection-label {
  font-weight: 600;
  color: #2b4f8c;
  font-size: 13px;
}

.detection-confidence {
  font-size: 11px;
  color: #666;
}

.hazards-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hazard-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  background: #fff5f5;
  border: 1px solid #ffe0e0;
  border-radius: 4px;
}

.hazard-number {
  background: #c53030;
  color: white;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
}

.hazard-text {
  font-size: 13px;
  color: #333;
  line-height: 1.5;
}

.suggestions-section {
  margin-bottom: 0;
}

.suggestion-item {
  background: #f9fafb;
  border: 1px solid #e9ecef;
  border-radius: 6px;
  padding: 14px;
  margin-bottom: 12px;
}

.suggestion-item:last-child {
  margin-bottom: 0;
}

.suggestion-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.suggestion-icon {
  font-size: 16px;
}

.suggestion-title {
  font-size: 14px;
  font-weight: 600;
  color: #2c3e50;
}

.suggestion-content {
  font-size: 13px;
  color: #555;
  line-height: 1.6;
  white-space: pre-wrap;
}

@media (max-width: 1024px) {
  .main-layout {
    flex-direction: column;
  }
  
  .result-section {
    min-height: 300px;
  }
}

@media (max-width: 768px) {
  .image-inspect-container {
    padding: 10px;
  }
  
  .inspect-title {
    font-size: 20px;
  }
  
  .upload-area {
    min-height: 300px;
  }
  
  .preview-image {
    max-height: 300px;
  }
}
</style>

<!-- 全局弹窗样式 -->
<style>
/* 遮罩层 */
.progress-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: rgba(15, 23, 42, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
  backdrop-filter: blur(8px);
  animation: overlayFadeIn 0.2s ease-out;
}

@keyframes overlayFadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

/* 弹窗卡片容器 */
.progress-card {
  background: white;
  border-radius: 20px;
  box-shadow: 
    0 0 0 1px rgba(0, 0, 0, 0.05),
    0 10px 40px rgba(0, 0, 0, 0.15),
    0 0 80px rgba(64, 158, 255, 0.1);
  min-width: 400px;
  max-width: 440px;
  overflow: hidden;
  animation: cardSlideIn 0.3s cubic-bezier(0.34, 1.56, 0.64, 1);
  position: relative;
}

@keyframes cardSlideIn {
  from {
    opacity: 0;
    transform: translateY(-30px) scale(0.9);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

/* 顶部装饰条 - 渐变色 */
.card-header {
  height: 6px;
  background: linear-gradient(90deg, #3b82f6, #6366f1, #8b5cf6);
  position: relative;
  overflow: hidden;
}

.card-header::after {
  content: '';
  position: absolute;
  top: 0;
  left: -100%;
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent);
  animation: shimmer 2s infinite;
}

@keyframes shimmer {
  0% { left: -100%; }
  100% { left: 100%; }
}

/* 内容区域 */
.card-body {
  padding: 36px 32px 32px;
  background: linear-gradient(180deg, #fafbff 0%, #ffffff 100%);
}
</style>