import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import { initClientDiagnostics } from './services/clientDiagnostics'

// 앱 기동 시 전역 에러·PWA·네트워크 진단 리스너 등록
initClientDiagnostics()

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
