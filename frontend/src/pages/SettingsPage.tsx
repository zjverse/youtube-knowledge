import { useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Typography, Card, Form, Input, Select, Switch, Button, Alert, message,
} from 'antd'
import { SaveOutlined, KeyOutlined } from '@ant-design/icons'
import { settingsApi, type SettingsData } from '../api'

const { Title, Text } = Typography

export default function SettingsPage() {
  const [form] = Form.useForm()
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ['settings'],
    queryFn: async () => {
      const res = await settingsApi.get()
      return res.data
    },
  })

  useEffect(() => {
    if (data) {
      form.setFieldsValue({
        ...data,
        ENABLE_AUDIO_TRANSCRIPTION: data.ENABLE_AUDIO_TRANSCRIPTION === 'true',
        ENABLE_GIT_PUSH: data.ENABLE_GIT_PUSH === 'true',
      })
    }
  }, [data, form])

  const saveMutation = useMutation({
    mutationFn: settingsApi.save,
    onSuccess: () => {
      message.success('配置已保存')
      queryClient.invalidateQueries({ queryKey: ['settings'] })
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.detail ?? '保存失败')
    },
  })

  const handleSave = () => {
    form.validateFields().then((values) => {
      const payload: SettingsData = {
        ...values,
        ENABLE_AUDIO_TRANSCRIPTION: values.ENABLE_AUDIO_TRANSCRIPTION ? 'true' : 'false',
        ENABLE_GIT_PUSH: values.ENABLE_GIT_PUSH ? 'true' : 'false',
      }
      saveMutation.mutate(payload)
    })
  }

  return (
    <div>
      <Title level={4}>配置管理</Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
        管理 API 密钥、转写服务和 Git 推送配置。密钥在界面上脱敏显示，未修改时保存不会覆盖。
      </Text>
      <Alert
        type="info"
        showIcon
        message="配置修改后即时生效，无需重启服务。"
        style={{ marginBottom: 16 }}
      />

      <Card loading={isLoading} style={{ maxWidth: 700 }}>
        <Form form={form} layout="vertical">
          {/* AI Config */}
          <Title level={5}>AI 配置</Title>
          <Form.Item
            name="OPENAI_API_KEY"
            label="OpenAI / 千问 API Key"
          >
            <Input.Password prefix={<KeyOutlined />} placeholder="sk-..." />
          </Form.Item>
          <Form.Item
            name="OPENAI_BASE_URL"
            label="API Base URL"
          >
            <Input placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1" />
          </Form.Item>
          <Form.Item
            name="OPENAI_MODEL"
            label="模型名称"
          >
            <Input placeholder="gpt-4o-mini" />
          </Form.Item>

          {/* YouTube Auth */}
          <Title level={5}>YouTube 认证</Title>
          <Form.Item
            name="YTDLP_COOKIES_FILE"
            label="Cookie 文件路径"
          >
            <Input placeholder="cookies/youtube.txt" />
          </Form.Item>
          <Form.Item
            name="YTDLP_COOKIES_FROM_BROWSER"
            label="浏览器 Cookie 来源"
          >
            <Input placeholder="chrome / safari / firefox（可选）" />
          </Form.Item>

          {/* Transcription */}
          <Title level={5}>转写配置</Title>
          <Form.Item
            name="ENABLE_AUDIO_TRANSCRIPTION"
            label="启用音频转写（无字幕时自动转写）"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="TRANSCRIPTION_PROVIDER"
            label="转写服务商"
          >
            <Select
              options={[
                { value: 'siliconflow', label: 'SiliconFlow（免费云端）' },
                { value: 'dashscope', label: 'DashScope / 百炼' },
                { value: 'modelscope', label: 'ModelScope / FunASR（本地）' },
              ]}
            />
          </Form.Item>
          <Form.Item
            name="SILICONFLOW_API_KEY"
            label="SiliconFlow API Key"
          >
            <Input.Password prefix={<KeyOutlined />} placeholder="sk-..." />
          </Form.Item>
          <Form.Item
            name="DASHSCOPE_API_KEY"
            label="DashScope API Key"
          >
            <Input.Password prefix={<KeyOutlined />} placeholder="sk-..." />
          </Form.Item>

          {/* Git */}
          <Title level={5}>Git 备份</Title>
          <Form.Item
            name="ENABLE_GIT_PUSH"
            label="启用自动 Git 推送"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="GIT_COMMIT_MESSAGE"
            label="Git 提交信息"
          >
            <Input placeholder="add youtube notes" />
          </Form.Item>

          <Form.Item>
            <Button
              type="primary"
              icon={<SaveOutlined />}
              loading={saveMutation.isPending}
              onClick={handleSave}
            >
              保存配置
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  )
}
