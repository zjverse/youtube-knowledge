import { Suspense, lazy } from 'react'
import { Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import { Layout, Menu, Spin, theme } from 'antd'
import {
  CloudUploadOutlined,
  HistoryOutlined,
  SettingOutlined,
} from '@ant-design/icons'
import TaskWebSocketBridge from './components/TaskWebSocketBridge'

const { Sider, Content } = Layout

const UploadPage = lazy(() => import('./pages/UploadPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))
const NoteDetailPage = lazy(() => import('./pages/NoteDetailPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))

const menuItems = [
  { key: '/upload', icon: <CloudUploadOutlined />, label: '上传与任务' },
  { key: '/history', icon: <HistoryOutlined />, label: '历史记录' },
  { key: '/settings', icon: <SettingOutlined />, label: '配置管理' },
]

export default function App() {
  const navigate = useNavigate()
  const location = useLocation()
  const { token } = theme.useToken()

  const selectedKey = location.pathname.startsWith('/note/')
    ? '/history'
    : location.pathname

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider theme="light" breakpoint="lg" collapsedWidth={80}>
        <div style={{ padding: '20px 16px', textAlign: 'center' }}>
          <h3 style={{ color: token.colorPrimary, margin: 0, fontSize: 16 }}>
            YouTube Knowledge
          </h3>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Content
          style={{
            margin: '24px 16px',
            padding: 24,
            background: token.colorBgContainer,
            borderRadius: 8,
            overflow: 'auto',
          }}
        >
          <Suspense fallback={<Spin size="large" style={{ display: 'block', margin: '100px auto' }} />}>
            <Routes>
              <Route path="/" element={<UploadPage />} />
              <Route path="/upload" element={<UploadPage />} />
              <Route path="/history" element={<HistoryPage />} />
              <Route path="/note/:id" element={<NoteDetailPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </Suspense>
        </Content>
      </Layout>
      <TaskWebSocketBridge />
    </Layout>
  )
}
