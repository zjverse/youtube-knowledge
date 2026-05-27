import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Typography, Card, Descriptions, Tag, Button, Space, Collapse,
  Input, message, Spin, Progress, Alert,
} from 'antd'
import {
  ArrowLeftOutlined, EditOutlined, SaveOutlined, CloseOutlined,
  DownloadOutlined, SyncOutlined,
} from '@ant-design/icons'
import ReactMarkdown from 'react-markdown'
import dayjs from 'dayjs'
import { tasksApi, STATUS_MAP } from '../api'

const { TextArea } = Input

export default function NoteDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const taskId = Number(id)

  const [editing, setEditing] = useState(false)
  const [markdownDraft, setMarkdownDraft] = useState('')

  const { data: task, isLoading } = useQuery({
    queryKey: ['task', taskId],
    queryFn: async () => {
      const res = await tasksApi.get(taskId)
      return res.data
    },
    enabled: !!taskId,
    refetchInterval: (q) => {
      const t = q.state.data
      return t && (t.status === 'processing' || t.status === 'pending') ? 2000 : false
    },
  })

  const { data: markdownData } = useQuery({
    queryKey: ['markdown', taskId],
    queryFn: async () => {
      const res = await tasksApi.getMarkdown(taskId)
      return res.data.content
    },
    enabled: !!taskId && task?.status === 'done',
  })

  const { data: transcriptData } = useQuery({
    queryKey: ['transcript', taskId],
    queryFn: async () => {
      const res = await tasksApi.getTranscript(taskId)
      return res.data.content
    },
    enabled: !!taskId && task?.status === 'done',
  })

  const updateMutation = useMutation({
    mutationFn: (content: string) => tasksApi.updateContent(taskId, { markdown_content: content }),
    onSuccess: () => {
      message.success('内容已保存')
      setEditing(false)
      queryClient.invalidateQueries({ queryKey: ['markdown', taskId] })
      queryClient.invalidateQueries({ queryKey: ['task', taskId] })
    },
    onError: () => {
      message.error('保存失败')
    },
  })

  const handleEdit = () => {
    setMarkdownDraft(markdownData || task?.markdown_content || '')
    setEditing(true)
  }

  const handleSave = () => {
    updateMutation.mutate(markdownDraft)
  }

  const handleExport = () => {
    const content = markdownData || task?.markdown_content || ''
    const blob = new Blob([content], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${task?.title || task?.video_id || 'note'}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  if (isLoading) {
    return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />
  }

  if (!task) {
    return <Alert type="error" message="任务不存在" />
  }

  const statusInfo = STATUS_MAP[task.status] || STATUS_MAP.pending
  const markdown = markdownData || task.markdown_content || ''
  const transcript = transcriptData || task.transcript_text || ''

  return (
    <div>
      {/* Top bar */}
      <Space style={{ marginBottom: 16 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/history')}>
          返回历史记录
        </Button>
        {task.status === 'done' && (
          <>
            {!editing ? (
              <Button icon={<EditOutlined />} onClick={handleEdit}>
                编辑笔记
              </Button>
            ) : (
              <Space>
                <Button
                  type="primary"
                  icon={<SaveOutlined />}
                  loading={updateMutation.isPending}
                  onClick={handleSave}
                >
                  保存
                </Button>
                <Button icon={<CloseOutlined />} onClick={() => setEditing(false)}>
                  取消
                </Button>
              </Space>
            )}
            <Button type="primary" icon={<DownloadOutlined />} onClick={handleExport}>
              导出 Markdown
            </Button>
          </>
        )}
        {task.status === 'processing' && (
          <Tag icon={<SyncOutlined spin />} color="processing">
            处理中
          </Tag>
        )}
      </Space>

      {/* Task info */}
      <Card style={{ marginBottom: 16 }}>
        <Descriptions bordered column={{ xs: 1, sm: 2, md: 3 }} size="small">
          <Descriptions.Item label="标题">{task.title || '-'}</Descriptions.Item>
          <Descriptions.Item label="频道">{task.channel || '-'}</Descriptions.Item>
          <Descriptions.Item label="URL">
            {task.url ? <a href={task.url} target="_blank" rel="noreferrer">{task.url}</a> : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="发布日期">{task.upload_date || '-'}</Descriptions.Item>
          <Descriptions.Item label="状态">
            <Tag color={statusInfo.color}>{statusInfo.text}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="创建时间">
            {task.created_at ? dayjs(task.created_at).format('YYYY-MM-DD HH:mm:ss') : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="完成时间">
            {task.completed_at ? dayjs(task.completed_at).format('YYYY-MM-DD HH:mm:ss') : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="耗时">
            {task.elapsed_seconds > 0
              ? `${Math.floor(task.elapsed_seconds / 60)}分${task.elapsed_seconds % 60}秒`
              : '-'}
          </Descriptions.Item>
        </Descriptions>
        {task.status === 'processing' && (
          <Progress
            percent={task.progress}
            status="active"
            format={() => `${task.progress}% — ${task.progress_stage || ''}`}
            style={{ marginTop: 12 }}
          />
        )}
        {task.status === 'failed' && task.error_message && (
          <Alert
            type="error"
            showIcon
            message="处理失败"
            description={<pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>{task.error_message}</pre>}
            style={{ marginTop: 12 }}
          />
        )}
      </Card>

      {/* Markdown note */}
      {task.status === 'done' && (
        <>
          <Card title="知识笔记" style={{ marginBottom: 16 }}>
            {editing ? (
              <TextArea
                value={markdownDraft}
                onChange={(e) => setMarkdownDraft(e.target.value)}
                rows={30}
                style={{ fontFamily: 'monospace', fontSize: 13 }}
              />
            ) : (
              <div style={{ maxWidth: 900 }}>
                <ReactMarkdown>{markdown}</ReactMarkdown>
              </div>
            )}
          </Card>

          {/* Transcript */}
          <Card title="原始字幕/转写文本" style={{ marginBottom: 16 }}>
            <Collapse
              items={[
                {
                  key: '1',
                  label: `查看字幕文本 (${transcript.length} 字)`,
                  children: (
                    <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>
                      {transcript || '无字幕数据'}
                    </Typography.Paragraph>
                  ),
                },
              ]}
            />
          </Card>

          {/* Description */}
          {task.description && (
            <Card title="视频简介" style={{ marginBottom: 16 }}>
              <Collapse
                items={[
                  {
                    key: '1',
                    label: '查看视频简介',
                    children: (
                      <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>
                        {task.description}
                      </Typography.Paragraph>
                    ),
                  },
                ]}
              />
            </Card>
          )}
        </>
      )}
    </div>
  )
}
