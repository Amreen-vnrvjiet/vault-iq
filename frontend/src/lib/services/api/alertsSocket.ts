/**
 * Separate WebSocket client for admin security alert notifications.
 * Connects to Main API WS /api/v1/ws/alerts using browser HttpOnly session cookie.
 * Server-to-client push only; never mutates authorization or policies.
 */

import { APP_CONFIG } from "@/lib/config";
import type { AlertsStreamClient } from "@/lib/services/types";
import type { AlertSocketEvent } from "@/types";

export const alertsSocketApi: AlertsStreamClient = {
  connect(onEvent, onStatus) {
    if (typeof window === "undefined") {
      return () => undefined;
    }

    onStatus?.("connecting");
    const socket = new WebSocket(`${APP_CONFIG.mainWsUrl}/api/v1/ws/alerts`);

    socket.onopen = () => onStatus?.("open");
    socket.onclose = () => onStatus?.("closed");
    socket.onerror = () => onStatus?.("closed");
    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as AlertSocketEvent;
        onEvent(parsed);
      } catch {
        // Ignore malformed payloads safely.
      }
    };

    return () => {
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        socket.close();
      }
    };
  },
};
