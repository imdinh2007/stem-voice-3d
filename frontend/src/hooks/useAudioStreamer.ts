import { useCallback, useEffect, useRef, useState } from "react";

export type MicMode = "off" | "ambient" | "ptt";

interface UseAudioStreamerOpts {
  modelBackend: string;
  onTranscript: (text: string) => void;
}

function getWsUrl(path: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}

export function useAudioStreamer({ modelBackend, onTranscript }: UseAudioStreamerOpts) {
  const [micMode, setMicMode] = useState<MicMode>("off");
  const [pttHeld, setPttHeld] = useState(false);
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recogRef = useRef<any>(null);
  const pttHeldRef = useRef(false);
  const micModeRef = useRef<MicMode>("off");

  useEffect(() => {
    pttHeldRef.current = pttHeld;
  }, [pttHeld]);

  useEffect(() => {
    micModeRef.current = micMode;
  }, [micMode]);

  const stopAll = useCallback(() => {
    if (recogRef.current) {
      try {
        recogRef.current.stop();
      } catch {
        // ignore
      }
      recogRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setLevel(0);
  }, []);

  const startMode = useCallback(
    async (mode: MicMode) => {
      stopAll();
      setError(null);
      setMicMode(mode);
      if (mode === "off") return;

      try {
        const ws = new WebSocket(getWsUrl("/ws/audio"));
        wsRef.current = ws;
        ws.onopen = () => {
          ws.send(JSON.stringify({ type: "mode", ambient: mode === "ambient" }));
        };

        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
        });
        streamRef.current = stream;

        const ctx = new AudioContext();
        audioCtxRef.current = ctx;
        await ctx.audioWorklet.addModule("/pcm-worklet.js");
        const source = ctx.createMediaStreamSource(stream);
        const worklet = new AudioWorkletNode(ctx, "pcm16-downsampler");

        worklet.port.onmessage = (e) => {
          const { pcm, rms } = e.data;
          if (typeof rms === "number") {
            setLevel(Math.min(1, rms * 5.0));
          }
          if (pcm && ws.readyState === WebSocket.OPEN) {
            const shouldSend =
              micModeRef.current === "ambient" || (micModeRef.current === "ptt" && pttHeldRef.current);
            if (shouldSend) {
              ws.send(pcm);
            }
          }
        };

        source.connect(worklet);

        // When running local offline mode, bridge browser Web Speech API (vi-VN) to /ws/audio transcript_fallback
        if (modelBackend === "local") {
          const SpeechRecognition =
            (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
          if (SpeechRecognition) {
            const recog = new SpeechRecognition();
            recog.lang = "vi-VN";
            recog.continuous = true;
            recog.interimResults = false;
            recog.onresult = (ev: any) => {
              const res = ev.results[ev.results.length - 1];
              if (res && res.isFinal) {
                const text = String(res[0].transcript || "").trim();
                if (text) {
                  const shouldFire =
                    micModeRef.current === "ambient" || (micModeRef.current === "ptt" && pttHeldRef.current);
                  if (shouldFire) {
                    onTranscript(text);
                    if (ws.readyState === WebSocket.OPEN) {
                      ws.send(
                        JSON.stringify({
                          type: "transcript_fallback",
                          text,
                          ambient: micModeRef.current === "ambient",
                        })
                      );
                    }
                  }
                }
              }
            };
            recog.onend = () => {
              if (micModeRef.current !== "off") {
                try {
                  recog.start();
                } catch {
                  // ignore
                }
              }
            };
            try {
              recog.start();
              recogRef.current = recog;
            } catch {
              // ignore browser speech start failure
            }
          }
        }
      } catch (err: any) {
        setError(err?.message || "Không truy cập được microphone");
        setMicMode("off");
        stopAll();
      }
    },
    [modelBackend, onTranscript, stopAll]
  );

  const commitPtt = useCallback(() => {
    setPttHeld(false);
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "commit" }));
    }
  }, []);

  useEffect(() => stopAll, [stopAll]);

  return {
    micMode,
    pttHeld,
    setPttHeld,
    commitPtt,
    level,
    error,
    startMode,
  };
}
