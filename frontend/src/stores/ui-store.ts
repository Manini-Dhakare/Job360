import { create } from "zustand";

export type ThemeMode = "light" | "dark";

export interface NotificationJobItem {
  title: string;
  company_name: string;
  source_url?: string;
}

export interface AppNotification {
  id: string;
  title: string;
  message: string;
  contactPhone?: string;
  sourceUrl?: string;
  jobs?: NotificationJobItem[];
  read: boolean;
  createdAt: string;
}

export type NewAppNotification = Omit<AppNotification, "id" | "read" | "createdAt">;

interface UIState {
  isSidebarOpen: boolean;
  activeJobId: string | null;
  isCustomizerOpen: boolean;
  theme: ThemeMode;
  notifications: AppNotification[];
  setSidebarOpen: (isOpen: boolean) => void;
  setActiveJobId: (jobId: string | null) => void;
  setCustomizerOpen: (isOpen: boolean) => void;
  setTheme: (theme: ThemeMode) => void;
  addNotification: (notif: NewAppNotification) => void;
  markAllNotificationsRead: () => void;
  clearNotifications: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  isSidebarOpen: false,
  activeJobId: null,
  isCustomizerOpen: false,
  theme: "light",
  notifications: [],
  setSidebarOpen: (isOpen) => set({ isSidebarOpen: isOpen }),
  setActiveJobId: (jobId) => set({ activeJobId: jobId }),
  setCustomizerOpen: (isOpen) => set({ isCustomizerOpen: isOpen }),
  setTheme: (theme) => {
    if (typeof window !== "undefined") {
      localStorage.setItem("job360-theme", theme);
      document.documentElement.classList.toggle("dark", theme === "dark");
    }
    set({ theme });
  },
  addNotification: (notif) =>
    set((state) => ({
      notifications: [
        {
          ...notif,
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          read: false,
          createdAt: new Date().toISOString(),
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
