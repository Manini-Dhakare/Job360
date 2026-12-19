import { create } from "zustand";

export interface UINotification {
  id: string;
  title: string;
  message: string;
  read?: boolean;
  createdAt: string;
  contactPhone?: string;
  jobs?: Array<Record<string, any>>;
  sourceUrl?: string;
}

interface UIState {
  isSidebarOpen: boolean;
  activeJobId: string | null;
  isCustomizerOpen: boolean;
  notifications: UINotification[];
  setSidebarOpen: (isOpen: boolean) => void;
  setActiveJobId: (jobId: string | null) => void;
  setCustomizerOpen: (isOpen: boolean) => void;
  addNotification: (notification: Omit<UINotification, "id" | "createdAt"> & { id?: string; createdAt?: string }) => void;
  markAllNotificationsRead: () => void;
  clearNotifications: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  isSidebarOpen: false,
  activeJobId: null,
  isCustomizerOpen: false,
  notifications: [],
  setSidebarOpen: (isOpen) => set({ isSidebarOpen: isOpen }),
  setActiveJobId: (jobId) => set({ activeJobId: jobId }),
  setCustomizerOpen: (isOpen) => set({ isCustomizerOpen: isOpen }),
  addNotification: (notification) =>
    set((state) => ({
      notifications: [
        {
          id: notification.id || `${Date.now()}`,
          title: notification.title,
          message: notification.message,
          read: notification.read ?? false,
          createdAt: notification.createdAt || new Date().toISOString(),
        },
        ...state.notifications,
      ],
    })),
  markAllNotificationsRead: () =>
    set((state) => ({
      notifications: state.notifications.map((n) => ({ ...n, read: true })),
    })),
  clearNotifications: () => set({ notifications: [] }),
}));
