import { useEffect, useRef, useState } from "react";
import { Minimize2 } from "lucide-react";
import { useSceneSocket } from "./hooks/useSceneSocket";
import { useAudioStreamer } from "./hooks/useAudioStreamer";
import { SceneCanvas } from "./components/SceneCanvas";
import { ClassroomToolbar } from "./components/ClassroomToolbar";
import { ParameterPanel } from "./components/ParameterPanel";
import { CommandBar } from "./components/CommandBar";
import { ToastStack } from "./components/ToastStack";

export function App() {
  const {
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
  } = useSceneSocket();

  const { micMode, pttHeld, setPttHeld, commitPtt, level, error: micError, startMode } =
    useAudioStreamer({
      modelBackend: scene.model_backend,
      onTranscript: setTranscript,
    });

  const [playing, setPlaying] = useState(true);
  const simTimeRef = useRef(0);

  // Hotkeys: P for Projector Mode, Space for Push-to-Talk, Ctrl+Z / Ctrl+Y for Undo/Redo
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA");
      if (inInput) return;

      if (e.key.toLowerCase() === "p" && !e.metaKey && !e.ctrlKey) {
        updateView({ projector_mode: !scene.view.projector_mode });
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault();
        undo();
      } else if (
        (e.metaKey || e.ctrlKey) &&
        (e.key.toLowerCase() === "y" || (e.shiftKey && e.key.toLowerCase() === "z"))
      ) {
        e.preventDefault();
        redo();
      } else if (e.code === "Space" && micMode === "ptt" && !e.repeat) {
        e.preventDefault();
        setPttHeld(true);
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === "Space" && micMode === "ptt") {
        commitPtt();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [scene.view.projector_mode, micMode, updateView, undo, redo, setPttHeld, commitPtt]);

  const isEmpty =
    scene.solids.length === 0 &&
    scene.graphs.length === 0 &&
    scene.physics.length === 0 &&
    scene.custom_visuals.length === 0;

  return (
    <main className="app-shell">
      <SceneCanvas scene={scene} playing={playing} simTimeRef={simTimeRef} />

      {isEmpty && !scene.view.projector_mode && (
        <div className="empty-hint">
          <h1>STEM Voice 3D</h1>
          <p>
            Bật <strong>Ambient / PTT</strong> để nói trực tiếp với <strong>MiniCPM-o 5.5</strong> hoặc chọn
            ví dụ nhanh bên dưới để dựng hình không gian, vẽ đồ thị và mô phỏng Vật lý thời gian thực.
          </p>
        </div>
      )}

      {scene.view.projector_mode ? (
        <button
          type="button"
          className="projector-exit"
          onClick={() => updateView({ projector_mode: false })}
          aria-label="Thoát chế độ trình chiếu"
        >
          <Minimize2 size={13} aria-hidden="true" style={{ verticalAlign: "middle", marginRight: 4 }} />
          Thoát trình chiếu (P)
        </button>
      ) : (
        <>
          <header className="top-hud">
            <div className="brand-pill">
              <span
                className={`status-dot ${connected ? "connected" : ""}`}
                title={connected ? "Đã kết nối server" : "Đang kết nối lại..."}
              />
              <span className="brand-title">STEM Voice 3D</span>
              <span className="brand-scene">{scene.title}</span>
              <span className="backend-chip">{scene.model_backend}</span>
            </div>

            <ClassroomToolbar
              view={scene.view}
              canUndo={scene.can_undo}
              canRedo={scene.can_redo}
              micMode={micMode}
              micLevel={level}
              pttHeld={pttHeld}
              onSetMicMode={startMode}
              onPttDown={() => setPttHeld(true)}
              onPttUp={commitPtt}
              onUpdateView={updateView}
              onUndo={undo}
              onRedo={redo}
              onClear={clearScene}
            />
          </header>

          <ParameterPanel
            scene={scene}
            playing={playing}
            onTogglePlay={() => setPlaying((p) => !p)}
            onResetTime={() => {
              simTimeRef.current = 0;
            }}
            onChangeParameter={setParameter}
          />

          <CommandBar
            transcript={micError ? `Lỗi mic: ${micError}` : transcript}
            onSubmit={(text) => sendCommand(text, false)}
          />
        </>
      )}

      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </main>
  );
}

export default App;
