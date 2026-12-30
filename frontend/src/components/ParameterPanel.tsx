import { Pause, Play, RotateCcw } from "lucide-react";
import type { SceneState } from "../types/scene";

interface Props {
  scene: SceneState;
  playing: boolean;
  onTogglePlay: () => void;
  onResetTime: () => void;
  onChangeParameter: (parameterId: string, value: number) => void;
}

export function ParameterPanel({
  scene,
  playing,
  onTogglePlay,
  onResetTime,
  onChangeParameter,
}: Props) {
  const activePhys = scene.physics[0];
  const hasContent = scene.parameters.length > 0 || scene.warnings.length > 0 || Boolean(activePhys);
  if (!hasContent) return null;

  return (
    <aside className="param-panel" aria-label="Thông số trực tiếp">
      <h2>
        <span>Thông số &amp; Điều khiển</span>
      </h2>

      {activePhys && (activePhys.kind === "projectile" || activePhys.kind === "wave") && (
        <div className="playback-row">
          <button type="button" className="tb-btn" onClick={onTogglePlay} aria-pressed={playing}>
            {playing ? <Pause size={14} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
            <span>{playing ? "Tạm dừng" : "Chạy"}</span>
          </button>
          <button type="button" className="tb-btn" onClick={onResetTime} aria-label="Chạy lại từ đầu">
            <RotateCcw size={14} aria-hidden="true" />
          </button>
        </div>
      )}

      {activePhys && activePhys.kind === "projectile" && (
        <div className="stat-grid">
          <div className="stat-card">
            <span className="stat-label">Độ cao Hmax</span>
            <span className="stat-val">{activePhys.computed.max_height} m</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Tầm xa R</span>
            <span className="stat-val">{activePhys.computed.range} m</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Thời gian bay T</span>
            <span className="stat-val">{activePhys.computed.flight_time} s</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Gia tốc g</span>
            <span className="stat-val">{activePhys.params.g} m/s²</span>
          </div>
        </div>
      )}

      {activePhys && activePhys.kind === "optics" && (
        <div className="stat-grid">
          <div className="stat-card">
            <span className="stat-label">Khoảng cách ảnh d'</span>
            <span className="stat-val">{activePhys.computed.at_infinity ? "∞" : `${activePhys.computed.image_distance} cm`}</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Độ phóng đại k</span>
            <span className="stat-val">{activePhys.computed.at_infinity ? "∞" : activePhys.computed.magnification}</span>
          </div>
          <div className="stat-card" style={{ gridColumn: "1 / -1" }}>
            <span className="stat-label">Tính chất ảnh</span>
            <span className="stat-val">{activePhys.computed.at_infinity ? "Ở vô cực" : activePhys.computed.is_real ? "Ảnh thật (ngược chiều)" : "Ảnh ảo (cùng chiều)"}</span>
          </div>
        </div>
      )}

      {scene.parameters.map((param) => (
        <div key={param.id} className="param-item">
          <label htmlFor={`param-${param.id}`}>
            <span>{param.label}</span>
            <span className="param-value">
              {param.value} {param.unit}
            </span>
          </label>
          <input
            id={`param-${param.id}`}
            type="range"
            min={param.min}
            max={param.max}
            step={param.step}
            value={param.value}
            onChange={(e) => onChangeParameter(param.id, Number(e.target.value))}
          />
        </div>
      ))}

      {scene.warnings.length > 0 && (
        <div className="warning-box" role="alert">
          {scene.warnings.map((w, i) => (
            <div key={i}>{w}</div>
          ))}
        </div>
      )}
    </aside>
  );
}
