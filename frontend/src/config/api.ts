/**
 * Centralized API configuration for V3 frontend.
 * Strictly points all client API requests to the active V3 backend.
 */

export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "http://127.0.0.1:8001";
