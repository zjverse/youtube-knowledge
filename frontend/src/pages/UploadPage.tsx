import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Typography, Card, Row, Col, Input, Button, Space, Tag, Progress,
  Alert, List, Checkbox, Select, message,
} from 'antd'
import {
  PlayCircleOutlined, StopOutlined, DeleteOutlined,
} from '@ant-design/icons'
import { tasksApi, STATUS_MAP, type VideoTask } from '../api'
import { useTaskStore } from '../store/taskStore'

const { Title, Text } = Typography
const { TextArea } = Input

export default function UploadPage() {
  const queryClient = useQueryClient()
  const { selectedTask, setSelectedTask } = useTaskStore()
  const [urls, setUrls] = useState('')
  const [noAi, setNoAi] = useState(false)
  const [force, setForce] = useState(false)
  const [authSources, setAuthSources] = useState<string[]>([])

  const { data: tasksData } = useQuery({
    queryKey: ['tasks'],
    queryFn: async () => {
      const res = await tasksApi.list()
      const list = Array.isArray(res.data) ? res.data : (res.data as any).data ?? []
      return list as VideoTask[]
    },
    refetchInterval: (q) => {
      const tasks = q.state.data ?? []
      return tasks.some((t: VideoTask) => t.status === 'processing' || t.status === 'pending') ? 2000 : false
    },
  })

  const tasks = tasksData ?? []
  const recentTasks = tasks.slice(0, 5)

  const submitMutation = useMutation({
    mutationFn: tasksApi.submit,
    onSuccess: () => {
      message.success('任务已提交')
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '提交失败')
    },
  })

  const stopMutation = useMutation({
    mutationFn: tasksApi.stop,
    onSuccess: () => {
      message.success('任务已停止')
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '停止失败')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: tasksApi.delete,
    onSuccess: () => {
      message.success('任务已删除')
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      if (selectedTask) setSelectedTask(null)
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '删除失败')
    },
  })

  const handleSubmit = () => {
    const urlList = urls
      .split('\n')
      .map((u) => u.trim())
      .filter(Boolean)
    if (urlList.length === 0) {
      message.warning('请输入至少一个 YouTube 链接')
      return
    }
    submitMutation.mutate({
      urls: urlList,
      no_ai: noAi,
      force,
      auth_sources: authSources,
    })
  }

  const task = selectedTask
  const statusInfo = task ? STATUS_MAP[task.status] || STATUS_MAP.pending : null

  return (
    <div>
      <Title level={4}>上传与任务</Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
        输入 YouTube 视频或播放列表链接，系统自动抓取、转写并生成 AI 知识笔记
      </Text>

      <Row gutter={[24, 24]}>
        {/* Left panel: Input */}
        <Col xs={24} lg={12}>
          <Card title="输入 YouTube 链接" style={{ marginBottom: 16 }}>
            <TextArea
              rows={6}
              value={urls}
              onChange={(e) => setUrls(e.target.value)}
              placeholder={'每行一个链接，支持单个视频和播放列表\nhttps://www.youtube.com/watch?v=xxx\nhttps://www.youtube.com/playlist?list=xxx'}
              style={{ marginBottom: 12 }}
            />
            <Space style={{ marginBottom: 12 }}>
              <Checkbox checked={noAi} onChange={(e) => setNoAi(e.target.checked)}>
                跳过 AI（仅生成基础笔记）
              </Checkbox>
              <Checkbox checked={force} onChange={(e) => setForce(e.target.checked)}>
                强制重处理
              </Checkbox>
            </Space>
            <br />
            <Select
              mode="multiple"
              placeholder="认证来源（可选）"
              value={authSources}
              onChange={setAuthSources}
              style={{ width: '100%', marginBottom: 12 }}
              options={[
                { value: 'yt:watchlater', label: '稍后观看' },
                { value: 'yt:liked', label: '收藏/喜欢' },
                { value: 'yt:history', label: '观看历史' },
                { value: 'yt:subscriptions', label: '订阅' },
              ]}
            />
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              loading={submitMutation.isPending}
              onClick={handleSubmit}
            >
              开始处理
            </Button>
          </Card>

          <Card title="最近任务" size="small">
            <List
              size="small"
              dataSource={recentTasks}
              renderItem={(item) => {
                const info = STATUS_MAP[item.status] || STATUS_MAP.pending
                const isSelected = selectedTask?.id === item.id
                return (
                  <List.Item
                    style={{
                      cursor: 'pointer',
                      background: isSelected ? '#f0f7ff' : undefined,
                      padding: '8px 12px',
                    }}
                    onClick={() => setSelectedTask(item)}
                  >
                    <Text strong style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {item.title || item.url || item.video_id}
                    </Text>
                    <Space>
                      <Tag color={info.color}>{info.text}</Tag>
                      {item.status === 'processing' && <Text type="secondary">{item.progress}%</Text>}
                    </Space>
                  </List.Item>
                )
              }}
              locale={{ emptyText: '暂无任务' }}
            />
          </Card>
        </Col>

        {/* Right panel: Task status */}
        <Col xs={24} lg={12}>
          {task ? (
            <Card title={`任务: ${task.title || task.url || task.video_id}`}>
              <Space style={{ marginBottom: 12 }}>
                <Tag color={statusInfo?.color}>{statusInfo?.text}</Tag>
                {task.error_message && <Text type="danger">{task.error_message}</Text>}
              </Space>

              <Progress
                percent={task.progress}
                status={
                  task.status === 'processing' ? 'active'
                    : task.status === 'failed' ? 'exception'
                      : task.status === 'done' ? 'success'
                        : 'normal'
                }
                format={() => `${task.progress}% — ${task.progress_stage || ''}`}
                style={{ marginBottom: 12 }}
              />

              {task.status === 'processing' && (
                <Alert
                  type="info"
                  showIcon
                  message={`已耗时 ${Math.floor(task.elapsed_seconds / 60)}分${task.elapsed_seconds % 60}秒`}
                  description={
                    task.estimated_remaining_seconds > 0
                      ? `预计剩余 ${Math.floor(task.estimated_remaining_seconds / 60)}分${task.estimated_remaining_seconds % 60}秒`
                      : undefined
                  }
                  style={{ marginBottom: 12 }}
                />
              )}

              {task.status === 'done' && (
                <Alert
                  type="success"
                  showIcon
                  message="处理完成"
                  description={`标题: ${task.title || '未知'}`}
                  style={{ marginBottom: 12 }}
                />
              )}

              {task.status === 'failed' && task.error_message && (
                <Alert
                  type="error"
                  showIcon
                  message="处理失败"
                  description={<pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>{task.error_message}</pre>}
                  style={{ marginBottom: 12 }}
                />
              )}

              <Space>
                {task.status === 'processing' && (
                  <Button
                    danger
                    icon={<StopOutlined />}
                    onClick={() => stopMutation.mutate(task.id)}
                    loading={stopMutation.isPending}
                  >
                    停止任务
                  </Button>
                )}
                <Button
                  danger
                  icon={<DeleteOutlined />}
                  disabled={task.status === 'processing'}
                  onClick={() => {
                    if (confirm('确认删除此任务？')) {
                      deleteMutation.mutate(task.id)
                    }
                  }}
                >
                  删除任务
                </Button>
              </Space>
            </Card>
          ) : (
            <Card>
              <Alert
                type="info"
                showIcon
                message="选择左侧任务查看详情，或提交新链接开始处理"
              />
            </Card>
          )}
        </Col>
      </Row>
    </div>
  )
}
