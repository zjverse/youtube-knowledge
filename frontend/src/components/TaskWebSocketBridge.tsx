import { useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useTaskStore } from '../store/taskStore'

export default function TaskWebSocketBridge() {
  const wsRef = useRef<WebSocket | null>(null)
  const queryClient = useQueryClient()

  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/api/ws/tasks`

    const connect = () => {
      const ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'task_update') {
            useTaskStore.getState().updateTask(data.task_id, {
              status: data.status,
              progress: data.progress,
              progress_stage: data.progress_stage,
              estimated_remaining_seconds: data.estimated_remaining_seconds,
              elapsed_seconds: data.elapsed_seconds,
            })
            queryClient.invalidateQueries({ queryKey: ['task', data.task_id] })
            queryClient.invalidateQueries({ queryKey: ['tasks'] })
          }
        } catch {
          // ignore parse errors
        }
      }

      ws.onclose = () => {
        setTimeout(connect, 3000)
      }

      ws.onerror = () => {
        ws.close()
      }
    }

    connect()

    return () => {
      wsRef.current?.close()
    }
  }, [queryClient])

  return null
}
