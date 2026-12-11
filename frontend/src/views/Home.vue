<template>
  <div class="home-container">
        <!-- 问答区域 -->
      <div class="qa-section">
        <div class="qa-header">
          <h1 class="qa-title">实验室安全问答</h1>
          <p class="qa-desc">请提出您关于实验室安全的问题</p>
        </div>

        <!-- 聊天消息区域 -->
        <div class="chat-container" ref="chatContainer">
          <div class="chat-messages">
            <div 
              v-for="(message, index) in messages" 
              :key="index" 
              class="message-item"
              :class="message.role === 'user' ? 'user-message' : 'ai-message'"
            >
              <!-- 用户消息 -->
              <div v-if="message.role === 'user'" class="message-content user-content">
                {{ message.content }}
              </div>
              <!-- AI 消息 - 格式化渲染 -->
              <div v-else class="message-content ai-content">
                <template v-if="Array.isArray(message.parsed)">
                  <div v-for="(section, i) in message.parsed" :key="i" class="answer-section">
                    <!-- 隐患类型 -->
                    <div v-if="section.type === 'hazard'" class="section-item">
                      <span class="section-label">隐患类型</span>
                      <span class="section-value">{{ section.content }}</span>
                    </div>
                    <!-- 风险等级 -->
                    <div v-else-if="section.type === 'risk'" class="section-item">
                      <span class="section-label">风险等级</span>
                      <span class="risk-badge" :style="{ background: getRiskColor(section.content) }">
                        {{ section.content }}
                      </span>
                    </div>
                    <!-- 处置步骤 -->
                    <div v-else-if="section.type === 'steps'" class="section-item">
                      <span class="section-label">处置步骤</span>
                      <div class="steps-content">
                        <div v-for="(step, j) in section.content.split(/(?=\d+\.\s)/g).filter(s => s.trim())" :key="j" class="step-item">
                          {{ step.trim() }}
                        </div>
                      </div>
                    </div>
                    <!-- 预防建议 -->
                    <div v-else-if="section.type === 'prevention'" class="section-item">
                      <span class="section-label">预防建议</span>
                      <div class="prevention-content">{{ section.content }}</div>
                    </div>
                    <!-- 普通文本 -->
                    <div v-else class="text-content">{{ section.content }}</div>
                  </div>
                </template>
                <template v-else>
                  <div style="white-space: pre-wrap;">{{ message.content }}</div>
                </template>
              </div>
            </div>
            
            <!-- Loading / Streaming unified display -->
            <div v-if="loading" class="message-item ai-message">
              <div class="message-content streaming-display">
                <span v-if="!streamingText" class="thinking-text">正在思考...</span>
                <span v-else>{{ streamingText }}</span>
                <span v-if="streamingText" class="cursor-blank">|</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 输入区域 -->
        <div class="input-section">
          <!-- 快捷问题按钮 -->
          <div class="quick-questions">
            <div class="question-buttons">
              <button 
                v-for="question in quickQuestions" 
                :key="question"
                @click="sendQuickQuestion(question)"
                class="question-btn"
              >
                {{ question }}
              </button>
            </div>
          </div>
          
          <!-- 输入框 -->
          <div class="input-wrapper">
          <el-input
            v-model="userMessage"
            placeholder="请输入您的问题..."
            class="message-input"
            @keyup.enter="sendMessage"
            :disabled="loading"
            clearable
          >
            <template #append>
              <el-button 
                @click="sendMessage" 
                :disabled="!userMessage.trim() || loading"
                type="primary"
              >
                发送
              </el-button>
            </template>
            </el-input>
          </div>
        </div>
      </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, computed } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'

// 格式化 AI 回答
const formatAnswer = (text) => {
  if (!text) return ''
  
  // 解析各字段
  const sections = []
  const lines = text.split('\n')
  let currentSection = null
  
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) continue
    
    if (trimmed.startsWith('隐患类型：')) {
      if (currentSection) sections.push(currentSection)
      currentSection = { type: 'hazard', title: '隐患类型', content: trimmed.replace('隐患类型：', '').trim() }
    } else if (trimmed.startsWith('风险等级：')) {
      if (currentSection) sections.push(currentSection)
      const level = trimmed.replace('风险等级：', '').trim()
      currentSection = { type: 'risk', title: '风险等级', content: level }
    } else if (trimmed.startsWith('处置步骤：')) {
      if (currentSection) sections.push(currentSection)
      currentSection = { type: 'steps', title: '处置步骤', content: trimmed.replace('处置步骤：', '').trim() }
    } else if (trimmed.startsWith('预防建议：')) {
      if (currentSection) sections.push(currentSection)
      currentSection = { type: 'prevention', title: '预防建议', content: trimmed.replace('预防建议：', '').trim() }
    } else if (currentSection) {
      currentSection.content += '\n' + trimmed
    } else {
      sections.push({ type: 'text', content: trimmed })
    }
  }
  if (currentSection) sections.push(currentSection)
  
  return sections
}

// 获取风险等级颜色
const getRiskColor = (level) => {
  if (level.includes('高')) return '#ef4444'
  if (level.includes('中')) return '#f59e0b'
  if (level.includes('低')) return '#10b981'
  return '#6b7280'
}

const userMessage = ref('')
const messages = ref([])
const chatContainer = ref(null)
const loading = ref(false)
const streamingText = ref('')
let currentStreamInterval = null // cleanup timer

// 获取当前登录用户ID
const getUserId = () => {
  try {
    const userStr = localStorage.getItem('lab_user')
    if (userStr) {
      const user = JSON.parse(userStr)
      return user.id || 1
    }
  } catch (e) {
    // ignore
  }
  return 1
}

// 快捷问题
const quickQuestions = ref([
  '实验室有哪些基本安全规范？',
  '发生化学品泄漏应该如何处理？',
  '如何正确使用灭火器？',
  '气瓶存放有哪些安全要求？',
  '实验室用电安全注意事项？',
  '化学品泄漏应急处理流程？'
])

const sendMessage = async () => {
  if (!userMessage.value.trim() || loading.value) return

  const message = userMessage.value.trim()
  messages.value.push({
    role: 'user',
    content: message
  })
  
  userMessage.value = ''
  loading.value = true
  streamingText.value = ''
  scrollToBottom()

  try {
    const response = await fetch('/api/qa/ask/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('lab_token')}`
      },
      body: JSON.stringify({ 
        user_id: getUserId(),
        question: message 
      })
    })

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    // Add placeholder for streaming message
    const msgIndex = messages.value.length
    messages.value.push({
      role: 'assistant',
      content: '',
      isStreaming: true,
      parsed: []
    })

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let fullAnswer = ''
    let buffer = ''
    let serverDone = false

    while (!serverDone) {
      const { done, value } = await reader.read()
      if (done) break
      
      // stream: true —— 必须。GBK 无关，中文在 UTF-8 里占 3 字节，
      // 一个汉字的字节被 TCP 分片切到两个 chunk 里时，stream:false 会把
      // 前后两半各解一次，结果是两个乱码方块。
      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split('\n')
      buffer = parts.pop() // Keep partial line
      
      for (const part of parts) {
        // 服务端会发显式终止帧 data: [DONE]，它不是 JSON，别喂给 JSON.parse
        if (part.trim() === 'data: [DONE]') {
          serverDone = true
          break
        }
        if (part.startsWith('data: ')) {
          try {
            const jsonStr = part.slice(6)
            const data = JSON.parse(jsonStr)
            if (data.content) {
              fullAnswer += data.content
              streamingText.value = fullAnswer
              
              // Update message immediately
              if (messages.value[msgIndex]) {
                messages.value[msgIndex].content = fullAnswer
              }
              scrollToBottom()
            }
          } catch (e) {
            console.error('Parse error:', e.message)
          }
        }
      }
    }
    
    // 服务端已明确结束，主动释放连接，不等垃圾回收
    if (serverDone) {
      try { await reader.cancel() } catch (e) { /* 已关闭 */ }
    }

    // Finalize
    const parsed = formatAnswer(fullAnswer)
    messages.value[msgIndex] = {
      role: 'assistant',
      content: fullAnswer,
      parsed: parsed
    }
    streamingText.value = ''
    
  } catch (error) {
    console.error('提问失败:', error)
    ElMessage.error('提问失败，请重试')
    if (streamingText.value) {
      streamingText.value = ''
    }
  } finally {
    loading.value = false
  }
}

const sendQuickQuestion = (question) => {
  userMessage.value = question
  sendMessage()
}

const scrollToBottom = () => {
  nextTick(() => {
    if (chatContainer.value) {
      const container = chatContainer.value
      container.scrollTop = container.scrollHeight
    }
  })
}

onMounted(() => {
  // 添加欢迎消息
  messages.value.push({
    role: 'assistant',
    content: '您好！我是实验室安全助手，有什么我可以帮助您的吗？'
  })
})
</script>

<style scoped>
.home-container {
  height: 100%;
  overflow: hidden;
  padding: 20px 24px;
  background: #f5f7fa;
  display: flex;
  flex-direction: column;
}

.qa-section {
  flex: 1;
  min-height: 0;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  border: 1px solid #e9ecef;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.qa-header {
  padding: 20px 24px;
  border-bottom: 1px solid #e9ecef;
  flex-shrink: 0;
}

.qa-title {
  font-size: 20px;
  font-weight: 600;
  color: #2c3e50;
  margin: 0 0 4px 0;
}

.qa-desc {
  font-size: 14px;
  color: #666;
  margin: 0;
}

.chat-container {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px;
}

.chat-messages {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.message-item {
  display: flex;
  margin-bottom: 8px;
}

.user-message {
  justify-content: flex-end;
}

.ai-message {
  justify-content: flex-start;
}

.message-content {
  max-width: 70%;
  padding: 12px 16px;
  border-radius: 8px;
  line-height: 1.6;
  word-wrap: break-word;
}

.user-message .message-content {
  background: #2c3e50;
  color: #fff;
  border-radius: 8px 8px 0 8px;
}

.ai-message .message-content {
  background: #f5f7fa;
  color: #333;
  border: 1px solid #e9ecef;
  border-radius: 8px 8px 8px 0;
}

.message-content.loading {
  color: #999;
  font-style: italic;
}

.quick-questions {
  padding: 0 0 10px 0;
  flex-shrink: 0;
}

.quick-questions .question-buttons {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding-bottom: 4px;
  scrollbar-width: thin;
}

.quick-questions .question-buttons::-webkit-scrollbar {
  height: 4px;
}

.quick-questions .question-buttons::-webkit-scrollbar-thumb {
  background: #d1d5db;
  border-radius: 2px;
}

.quick-questions .question-btn {
  padding: 6px 14px;
  background: #f0f7ff;
  border: 1px solid #bfdbfe;
  border-radius: 16px;
  color: #2563eb;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
  white-space: nowrap;
  flex-shrink: 0;
}

.quick-questions .question-btn:hover {
  background: #dbeafe;
  border-color: #93c5fd;
  transform: translateY(-1px);
}

.input-wrapper {
  flex-shrink: 0;
}

.question-title {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 12px;
}

.question-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.question-btn {
  padding: 8px 16px;
  background: #f5f7fa;
  border: 1px solid #e9ecef;
  border-radius: 4px;
  color: #2c3e50;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.3s ease;
  white-space: nowrap;
}

.question-btn:hover {
  background: #e9ecef;
  border-color: #dcdfe6;
}

.input-section {
  padding: 16px 24px;
  border-top: 1px solid #e9ecef;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
}

.message-input {
  width: 100%;
}

@media (max-width: 768px) {
  .home-container {
    padding: 0;
  }
  
  .qa-section {
    height: calc(100vh - 116px);
  }
  
  .qa-header,
  .chat-container,
  .quick-questions,
  .input-section {
    padding: 16px;
  }
  
  .message-content {
    max-width: 85%;
  }
}

@media (max-width: 480px) {
  .qa-title {
    font-size: 18px;
  }
  
  .question-btn {
    font-size: 13px;
    padding: 6px 12px;
  }
}

.user-content {
  background: #2c3e50;
  color: #fff;
  border-radius: 8px 8px 0 8px;
}

.ai-content {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px 8px 8px 0;
  padding: 16px;
}

.answer-section {
  margin-bottom: 12px;
}

.answer-section:last-child {
  margin-bottom: 0;
}

.section-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

/* Unified streaming display styles */
.streaming-display {
  min-height: 24px;
  white-space: pre-wrap;
  line-height: 1.6;
}

.thinking-text {
  color: #94a3b8;
  font-style: italic;
  animation: pulse 1.5s ease-in-out infinite;
}

.cursor-blank {
  display: inline-block;
  width: 2px;
  height: 1.2em;
  background-color: #2c3e50;
  margin-left: 1px;
  vertical-align: middle;
  animation: cursorBlink 0.8s step-end infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

@keyframes cursorBlink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

.section-label {
  font-size: 12px;
  font-weight: 600;
  color: #6b7280;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.section-value {
  font-size: 14px;
  color: #1f2937;
  font-weight: 500;
}

.risk-badge {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 4px;
  color: white;
  font-size: 14px;
  font-weight: 600;
  width: fit-content;
}

.steps-content {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.step-item {
  padding: 8px 12px;
  background: #f0f9ff;
  border-left: 3px solid #3b82f6;
  border-radius: 0 4px 4px 0;
  font-size: 13px;
  line-height: 1.5;
  color: #374151;
}

.prevention-content {
  padding: 10px 14px;
  background: #f0fdf4;
  border-left: 3px solid #10b981;
  border-radius: 0 4px 4px 0;
  font-size: 13px;
  line-height: 1.6;
  color: #374151;
}

.text-content {
  font-size: 14px;
  line-height: 1.6;
  color: #374151;
}
</style>
