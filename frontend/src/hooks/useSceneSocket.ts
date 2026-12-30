import { useCallback, useEffect, useRef, useState } from "react";
import type { SceneState, ToastEvent, ViewOptions } from "../types/scene";

const INITIAL_SCENE: SceneState = {
  revision: 0,
  coord_mode: "3d_z_up",
  title: "STEM Voice 3D",
  view: {
    textbook_dashed_hidden: true,
    solid_translucent: true,
    show_labels: true,
    show_measurements: true,
    show_axes: false,
    axes_dims: 3,
    projector_mode: false,
  },
  solids: [],
  graphs: [],
  physics: [],
  custom_visuals: [],
  parameters: [],
  warnings: [],
  can_undo: false,
  can_redo: false,
  model_backend: "local",
};

function getWsUrl(path: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}

export function useSceneSocket() {
  const [scene, setScene] = useState<SceneState>(INITIAL_SCENE);
  const [connected, setConnected] = useState(false);
  const [toasts, setToasts] = useState<ToastEvent[]>([]);
  const [transcript, setTranscript] = useState<string>("");
  const wsRef = useRef<WebSocket | null>(null);
  const retryTimer = useRef<number | null>(null);

  const pushToasts = useCallback((incoming: ToastEvent[]) => {
    if (!incoming || incoming.length === 0) return;
    setToasts((prev) => {
      const merged = [...incoming, ...prev];
      return merged.slice(0, 5);
    });
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  useEffect(() => {
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      const ws = new WebSocket(getWsUrl("/ws/scene"));
      wsRef.current = ws;

      ws.onopen = () => {
        if (!disposed) setConnected(true);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "scene_update" && msg.scene) {
            setScene(msg.scene);
            if (Array.isArray(msg.toasts) && msg.toasts.length > 0) {
              pushToasts(msg.toasts);
            }
          } else if (msg.type === "transcript" && typeof msg.text === "string") {
            setTranscript(msg.text);
          } else if (msg.type === "toast" && msg.toast) {
            pushToasts([msg.toast]);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (!disposed) {
          setConnected(false);
          retryTimer.current = window.setTimeout(connect, 1500);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();
    return () => {
      disposed = true;
      if (retryTimer.current) window.clearTimeout(retryTimer.current);
      wsRef.current?.close();
    };
  }, [pushToasts]);

  const sendCommand = useCallback(async (text: string, ambientMode = false) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setTranscript(trimmed);
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: trimmed, ambient_mode: ambientMode }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.scene) setScene(data.scene);
      if (Array.isArray(data.toasts)) pushToasts(data.toasts);
    }
  }, [pushToasts]);

  const setParameter = useCallback((parameterId: string, value: number) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "parameter", parameter_id: parameterId, value }));
    } else {
      fetch("/api/parameter", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ parameter_id: parameterId, value }),
      }).catch(() => {});
    }
  }, []);

  const updateView = useCallback((options: Partial<ViewOptions>) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "view", options }));
    } else {
      fetch("/api/view", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(options),
      }).catch(() => {});
    }
  }, []);

  const undo = useCallback(() => {
    fetch("/api/undo", { method: "POST" }).catch(() => {});
  }, []);

  const redo = useCallback(() => {
    fetch("/api/redo", { method: "POST" }).catch(() => {});
  }, []);

  const clearScene = useCallback(() => {
    fetch("/api/clear", { method: "POST" }).catch(() => {});
  }, []);

  return {
    scene,
    connected,
    toasts,
    transcript,
    setTranscript,
    dismissToast,
    sendCommand,
    setParameter,
    updateView,
    undo,
    redo,
    clearScene,
  };
}
