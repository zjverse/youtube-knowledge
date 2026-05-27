import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Typography, Table, Tag, Button, Space, Modal, message,
} from 'antd'
import {
  EyeOutlined, ReloadOutlined, DeleteOutlined,
} from '@ant-design/icons'
import dayjs from 'dayjs'
import { tasksApi, STATUS_MAP, type VideoTask } from '../api'

const { Title } = Typography

export default function HistoryPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: tasks, isLoading } = useQuery({
    queryKey: ['tasks'],
    queryFn: async () => {
      const res = await tasksApi.list()
      return (Array.isArray(res.data) ? res.data : (res.data as any).data ?? []) as VideoTask[]
    },
    refetchInterval: (q) => {
      const data = q.state.data ?? []
      return data.some((t: VideoTask) => t.status === 'processing' || t.status === 'pending') ? 2000 : false
    },
  })

  const deleteMutation = useMutation({
    mutationFn: tasksApi.delete,
    onSuccess: () => {
      message.success('任务已删除')
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '删除失败')
    },
  })

  const regenerateMutation = useMutation({
    mutationFn: tasksApi.regenerate,
    onSuccess: () => {
      message.success('已启动重新生成')
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '重新生成失败')
    },
  })

  const columns = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      render: (text: string, record: VideoTask) => (
        <a onClick={() => navigate(`/note/${record.id}`)}>{text || record.url || record.video_id}</a>
      ),
    },
    {
      title: '频道',
      dataIndex: 'channel',
      key: 'channel',
      width: 150,
      ellipsis: true,
    },
    {
      title: '发布日期',
      dataIndex: 'upload_date',
      key: 'upload_date',
      width: 120,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const info = STATUS_MAP[status] || STATUS_MAP.pending
        return <Tag color={info.color}>{info.text}</Tag>
      },
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 170,
      render: (v: string) => v ? dayjs(v).format('YYYY-MM-DD HH:mm:ss') : '-',
    },
    {
      title: '操作',
      key: 'actions',
      width: 200,
      render: (_: unknown, record: VideoTask) => (
        <Space>
          <Button
            size="small"
            icon={<EyeOutlined />}
            disabled={record.status !== 'done'}
            onClick={() => navigate(`/note/${record.id}`)}
          >
            查看
          </Button>
          <Button
            size="small"
            icon={<ReloadOutlined />}
            disabled={record.status === 'processing'}
            onClick={() => regenerateMutation.mutate(record.id)}
          >
            重新生成
          </Button>
          <Button
            size="small"
            danger
            icon={<DeleteOutlined />}
            disabled={record.status === 'processing'}
            onClick={() => {
              Modal.confirm({
                title: '确认删除',
                content: record.title || record.url || record.video_id,
                okText: '删除',
                okButtonProps: { danger: true },
                onOk: () => deleteMutation.mutate(record.id),
              })
            }}
          >
            删除
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Title level={4}>历史记录</Title>
      <Table
        columns={columns}
        dataSource={tasks}
        rowKey="id"
        loading={isLoading}
        pagination={{ pageSize: 10 }}
      />
    </div>
  )
}
