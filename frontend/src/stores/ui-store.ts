import { create } from "zustand";

export type ThemeMode = "light" | "dark";

interface UIState {
  isSidebarOpen: boolean;
  activeJobId: string | null;
  isCustomizerOpen: boolean;
  theme: ThemeMode;
  setSidebarOpen: (isOpen: boolean) => void;
  setActiveJobId: (jobId: string | null) => void;
  setCustomizerOpen: (isOpen: boolean) => void;
  setTheme: (theme: ThemeMode) => void;
}

export const useUIStore = create<UIState>((set) => ({
  isSidebarOpen: false,
  activeJobId: null,
  isCustomizerOpen: false,
  theme: "light",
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
}));
