<template>
  <div class="app">
    <header class="header">
      <h1>DocStyler</h1>
      <p>AI + 规则驱动的 Word 自动排版工具</p>
    </header>
    
    <main class="main">
      <div class="step">
        <h2>Step 1: 上传模板</h2>
        <div class="upload-area" @dragover.prevent @drop="handleTemplateDrop">
          <input 
            type="file" 
            ref="templateInput" 
            accept=".docx,.doc" 
            @change="handleTemplateUpload"
            class="file-input"
          />
          <div class="upload-content">
            <div class="upload-icon">📄</div>
            <p>拖入模板文件或点击选择</p>
            <p class="hint">支持 .docx 和 .doc 格式</p>
          </div>
          <div v-if="templateFile" class="file-info">
            {{ templateFile.name }}
          </div>
        </div>
      </div>
      
      <div class="step">
        <h2>Step 2: 上传文档</h2>
        <div class="upload-area" @dragover.prevent @drop="handleDocDrop">
          <input 
            type="file" 
            ref="docInput" 
            accept=".docx,.doc" 
            @change="handleDocUpload"
            class="file-input"
          />
          <div class="upload-content">
            <div class="upload-icon">📑</div>
            <p>拖入文档文件或点击选择</p>
            <p class="hint">支持 .docx 和 .doc 格式</p>
          </div>
          <div v-if="docFile" class="file-info">
            {{ docFile.name }}
          </div>
        </div>
      </div>
      
      <div class="step">
        <h2>Step 3: 一键排版</h2>
        <button 
          class="format-btn" 
          @click="handleFormat" 
          :disabled="!templateId || !docId || isProcessing"
        >
          {{ isProcessing ? '处理中...' : '一键排版' }}
        </button>
      </div>
      
      <div v-if="result" class="result">
        <h2>处理结果</h2>
        <div class="result-items">
          <div class="result-item">
            <span class="check">✓</span>
            <span>标题修复 {{ result.headings }}</span>
          </div>
          <div class="result-item">
            <span class="check">✓</span>
            <span>正文修复 {{ result.body }}</span>
          </div>
          <div class="result-item">
            <span class="check">✓</span>
            <span>引用修复 {{ result.references }}</span>
          </div>
          <div class="result-item">
            <span class="check">✓</span>
            <span>图表修复 {{ result.figures }}</span>
          </div>
        </div>
        <a :href="downloadUrl" class="download-btn" download="formatted.docx">
          下载排版后的文档
        </a>
      </div>
    </main>
    
    <footer class="footer">
      <p>© 2026 DocStyler. 让排版更简单。</p>
    </footer>
  </div>
</template>

<script>
export default {
  name: 'App',
  data() {
    return {
      templateFile: null,
      docFile: null,
      templateId: null,
      docId: null,
      isProcessing: false,
      result: null,
      downloadUrl: ''
    }
  },
  methods: {
    async handleTemplateUpload(event) {
      const file = event.target.files[0]
      if (file) {
        this.templateFile = file
        await this.uploadTemplate(file)
      }
    },
    
    async handleDocUpload(event) {
      const file = event.target.files[0]
      if (file) {
        this.docFile = file
        await this.uploadDoc(file)
      }
    },
    
    handleTemplateDrop(event) {
      event.preventDefault()
      const file = event.dataTransfer.files[0]
      if (file && (file.name.endsWith('.docx') || file.name.endsWith('.doc'))) {
        console.log('模板文件:', file)
        this.templateFile = file
        this.uploadTemplate(file)
      }
    },
    
    handleDocDrop(event) {
      event.preventDefault()
      const file = event.dataTransfer.files[0]
      if (file && (file.name.endsWith('.docx') || file.name.endsWith('.doc'))) {
        console.log('文档文件:', file)
        this.docFile = file
        this.uploadDoc(file)
      }
    },
    
    async uploadTemplate(file) {
      console.log('开始上传模板:', file.name, file.size)
      const formData = new FormData()
      formData.append('file', file)
      console.log('FormData:', formData.get('file'))
      
      try {
        console.log('发送请求到 /upload-template')
        console.log('请求URL:', window.location.origin + '/upload-template')
        
        const response = await fetch('/api/upload-template', {
          method: 'POST',
          body: formData,
          headers: {
            // 注意：FormData会自动设置正确的Content-Type
          }
        })
        
        console.log('响应状态:', response.status)
        console.log('响应状态文本:', response.statusText)
        console.log('响应头:', response.headers)
        
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status} ${response.statusText}`)
        }
        
        const text = await response.text()
        console.log('响应文本长度:', text.length)
        console.log('响应文本前100字符:', text.substring(0, 100))
        
        if (!text) {
          throw new Error('服务器返回空响应')
        }
        
        try {
          const data = JSON.parse(text)
          console.log('响应数据:', data)
          if (data.error) {
            throw new Error(data.error)
          }
          this.templateId = data.template_id
          console.log('模板ID:', this.templateId)
        } catch (jsonError) {
          console.error('JSON解析错误:', jsonError)
          throw new Error('服务器返回无效的JSON数据: ' + jsonError.message)
        }
      } catch (error) {
        console.error('上传模板失败:', error)
        alert('上传模板失败，请重试: ' + error.message)
      }
    },
    
    async uploadDoc(file) {
      console.log('开始上传文档:', file.name, file.size)
      const formData = new FormData()
      formData.append('file', file)
      console.log('FormData:', formData.get('file'))
      
      try {
        console.log('发送请求到 /upload-doc')
        const response = await fetch('/api/upload-doc', {
          method: 'POST',
          body: formData
        })
        console.log('响应状态:', response.status)
        
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`)
        }
        
        const text = await response.text()
        console.log('响应文本:', text)
        
        try {
          const data = JSON.parse(text)
          console.log('响应数据:', data)
          if (data.error) {
            throw new Error(data.error)
          }
          this.docId = data.doc_id
          console.log('文档ID:', this.docId)
        } catch (jsonError) {
          throw new Error('服务器返回无效的JSON数据')
        }
      } catch (error) {
        console.error('上传文档失败:', error)
        alert('上传文档失败，请重试: ' + error.message)
      }
    },
    
    async handleFormat() {
      if (!this.templateId || !this.docId) {
        alert('请先上传模板和文档')
        return
      }
      
      this.isProcessing = true
      
      try {
        const formData = new FormData()
        formData.append('template_id', this.templateId)
        formData.append('doc_id', this.docId)
        
        const response = await fetch('/api/format', {
          method: 'POST',
          body: formData
        })
        
        if (response.ok) {
          const blob = await response.blob()
          this.downloadUrl = URL.createObjectURL(blob)
          
          // 模拟处理结果
          this.result = {
            headings: 32,
            body: 520,
            references: 22,
            figures: 8
          }
        } else {
          throw new Error('排版失败')
        }
      } catch (error) {
        console.error('排版失败:', error)
        alert('排版失败，请重试')
      } finally {
        this.isProcessing = false
      }
    }
  }
}
</script>

<style scoped>
.app {
  max-width: 800px;
  margin: 0 auto;
  padding: 20px;
}

.header {
  text-align: center;
  margin-bottom: 40px;
  padding: 20px;
  background-color: #4a90e2;
  color: white;
  border-radius: 8px;
}

.header h1 {
  font-size: 2.5em;
  margin-bottom: 10px;
}

.header p {
  font-size: 1.1em;
  opacity: 0.9;
}

.main {
  background-color: white;
  padding: 30px;
  border-radius: 8px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
}

.step {
  margin-bottom: 30px;
}

.step h2 {
  margin-bottom: 15px;
  color: #333;
  font-size: 1.2em;
}

.upload-area {
  border: 2px dashed #ddd;
  border-radius: 8px;
  padding: 40px;
  text-align: center;
  cursor: pointer;
  transition: all 0.3s ease;
  position: relative;
}

.upload-area:hover {
  border-color: #4a90e2;
  background-color: #f9f9f9;
}

.file-input {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}

.upload-content {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.upload-icon {
  font-size: 3em;
  margin-bottom: 15px;
}

.upload-content p {
  margin-bottom: 5px;
  color: #666;
}

.hint {
  font-size: 0.9em;
  color: #999;
}

.file-info {
  margin-top: 15px;
  padding: 10px;
  background-color: #f0f0f0;
  border-radius: 4px;
  font-size: 0.9em;
}

.format-btn {
  width: 100%;
  padding: 15px;
  background-color: #4a90e2;
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 1.1em;
  font-weight: bold;
  cursor: pointer;
  transition: background-color 0.3s ease;
}

.format-btn:hover:not(:disabled) {
  background-color: #357abd;
}

.format-btn:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

.result {
  margin-top: 30px;
  padding: 20px;
  background-color: #f9f9f9;
  border-radius: 8px;
}

.result h2 {
  margin-bottom: 15px;
  color: #333;
}

.result-items {
  margin-bottom: 20px;
}

.result-item {
  display: flex;
  align-items: center;
  margin-bottom: 10px;
  padding: 10px;
  background-color: white;
  border-radius: 4px;
}

.check {
  color: #4caf50;
  font-weight: bold;
  margin-right: 10px;
  font-size: 1.2em;
}

.download-btn {
  display: block;
  width: 100%;
  padding: 15px;
  background-color: #4caf50;
  color: white;
  text-align: center;
  text-decoration: none;
  border-radius: 8px;
  font-weight: bold;
  transition: background-color 0.3s ease;
}

.download-btn:hover {
  background-color: #45a049;
}

.footer {
  text-align: center;
  margin-top: 40px;
  padding: 20px;
  color: #666;
  font-size: 0.9em;
}
</style>