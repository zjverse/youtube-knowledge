import { create } from 'zustand'
import type { VideoTask } from '../api'

interface TaskState {
  tasks: VideoTask[]
  selectedTask: VideoTask | null
  setTasks: (tasks: VideoTask[]) => void
  setSelectedTask: (task: VideoTask | null) => void
  updateTask: (taskId: number, updates: Partial<VideoTask>) => void
}

export const useTaskStore = create<TaskState>((set) => ({
  tasks: [],
  selectedTask: null,

  setTasks: (tasks) => set({ tasks }),

  setSelectedTask: (task) => set({ selectedTask: task }),

  updateTask: (taskId, updates) =>
    set((state) => ({
      tasks: state.tasks.map((t) =>
        t.id === taskId ? { ...t, ...updates } : t
      ),
      selectedTask:
        state.selectedTask?.id === taskId
          ? { ...state.selectedTask, ...updates }
          : state.selectedTask,
    })),
}))
