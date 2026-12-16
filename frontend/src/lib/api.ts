/**
 * Authentication and Storage Utilities for Client-Side Session State
 */
export { apiClient } from "./api-client";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("job360_access_token");
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem("job360_access_token", token);
  } else {
    localStorage.removeItem("job360_access_token");
    localStorage.removeItem("job360_refresh_token");
    localStorage.removeItem("job360_user");
  }
}

export function getStoredUser(): any | null {
  if (typeof window === "undefined") return null;
  const user = localStorage.getItem("job360_user");
  try {
    return user ? JSON.parse(user) : null;
  } catch {
    return null;
  }
}

export function setStoredUser(user: any | null): void {
  if (typeof window === "undefined") return;
  if (user) {
    localStorage.setItem("job360_user", JSON.stringify(user));
  } else {
    localStorage.removeItem("job360_user");
  }
}
