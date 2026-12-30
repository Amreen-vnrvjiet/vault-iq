"use client";

import { useEffect, useState } from "react";
import { alertsStreamClient } from "@/lib/services";
import type { AlertSocketEvent } from "@/types";

export type SocketConnectionState = "connecting" | "open" | "closed";

export function useAlertsStream(
  enabled: boolean,
  onEvent?: (event: AlertSocketEvent) => void
): SocketConnectionState {
  const [status, setStatus] = useState<SocketConnectionState>("closed");

  useEffect(() => {
    if (!enabled) {
      setStatus("closed");
      return;
    }
    const disconnect = alertsStreamClient.connect(
      (evt) => {
        onEvent?.(evt);
      },
      (nextStatus) => {
        setStatus(nextStatus);
      }
    );
    return disconnect;
  }, [enabled, onEvent]);

  return status;
}
