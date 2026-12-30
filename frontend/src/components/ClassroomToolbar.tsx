import { useRef } from "react";
import {
  Box,
  Compass,
  Eye,
  Mic,
  MicOff,
  Maximize2,
  Radio,
  Redo2,
  Ruler,
  Tag,
  Trash2,
  Undo2,
} from "lucide-react";
import type { ViewOptions } from "../types/scene";
import type { MicMode } from "../hooks/useAudioStreamer";
import { useToolbarFocusgroup } from "../hooks/useToolbarFocusgroup";

interface Props {
  view: ViewOptions;
  canUndo: boolean;
  canRedo: boolean;
  micMode: MicMode;
  micLevel: number;
  pttHeld: boolean;
  onSetMicMode: (mode: MicMode) => void;
  onPttDown: () => void;
  onPttUp: () => void;
  onUpdateView: (patch: Partial<ViewOptions>) => void;
  onUndo: () => void;
  onRedo: () => void;
  onClear: () => void;
}

export function ClassroomToolbar({
  view,
  canUndo,
  canRedo,
  micMode,
  micLevel,
  pttHeld,
  onSetMicMode,
  onPttDown,
  onPttUp,
  onUpdateView,
  onUndo,
  onRedo,
  onClear,
}: Props) {
  const barRef = useRef<HTMLDivElement>(null);
  useToolbarFocusgroup(barRef);

  return (
    <div
      ref={barRef}
      role="toolbar"
      aria-label="Thanh điều khiển lớp học"
      className="classroom-toolbar"
      {...({ focusgroup: "toolbar wrap" } as any)}
    >
      <div role="group" aria-label="Micro" className="toolbar-group">
        <button
          type="button"
          className={`tb-btn ${micMode === "ambient" ? "mic-active" : ""}`}
          aria-pressed={micMode === "ambient"}
          aria-label="Chế độ Smart Ambient (nghe liên tục)"
          title="Smart Ambient: nghe liên tục & bỏ qua tiếng ồn"
          onClick={() => onSetMicMode(micMode === "ambient" ? "off" : "ambient")}
        >
          {micMode === "ambient" ? <Radio size={15} aria-hidden="true" /> : <Mic size={15} aria-hidden="true" />}
          <span>Ambient</span>
        </button>

        <button
          type="button"
          className={`tb-btn ${micMode === "ptt" && pttHeld ? "mic-active" : ""}`}
          aria-pressed={micMode === "ptt"}
          aria-label="Push-to-Talk (giữ Space để nói)"
          title="Push-to-Talk: giữ nút hoặc phím Space để nói"
          onClick={() => {
            if (micMode !== "ptt") onSetMicMode("ptt");
          }}
          onPointerDown={() => {
            if (micMode === "ptt") onPttDown();
          }}
          onPointerUp={() => {
            if (micMode === "ptt") onPttUp();
          }}
          onPointerLeave={() => {
            if (micMode === "ptt" && pttHeld) onPttUp();
          }}
        >
          {micMode === "off" ? <MicOff size={15} aria-hidden="true" /> : <Mic size={15} aria-hidden="true" />}
          <span>PTT</span>
        </button>

        {micMode !== "off" && (
          <div className="mic-meter" aria-hidden="true">
            <div className="mic-meter-fill" style={{ transform: `scaleX(${Math.max(0.06, micLevel)})` }} />
          </div>
        )}
      </div>

      <span role="separator" aria-orientation="vertical" className="toolbar-sep" />

      <div role="group" aria-label="Lịch sử" className="toolbar-group">
        <button
          type="button"
          className="tb-btn"
          aria-label="Hoàn tác"
          title="Hoàn tác (Ctrl+Z)"
          aria-disabled={!canUndo}
          onClick={() => {
            if (canUndo) onUndo();
          }}
        >
          <Undo2 size={15} aria-hidden="true" />
        </button>
        <button
          type="button"
          className="tb-btn"
          aria-label="Làm lại"
          title="Làm lại (Ctrl+Y)"
          aria-disabled={!canRedo}
          onClick={() => {
            if (canRedo) onRedo();
          }}
        >
          <Redo2 size={15} aria-hidden="true" />
        </button>
        <button
          type="button"
          className="tb-btn"
          aria-label="Xóa bảng"
          title="Xóa bảng"
          onClick={onClear}
        >
          <Trash2 size={15} aria-hidden="true" />
        </button>
      </div>

      <span role="separator" aria-orientation="vertical" className="toolbar-sep" />

      <div role="group" aria-label="Hiển thị sách giáo khoa" className="toolbar-group">
        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.textbook_dashed_hidden}
          aria-label="Nét đứt cạnh khuất"
          title="Nét đứt cho cạnh khuất (SGK Việt Nam)"
          onClick={() => onUpdateView({ textbook_dashed_hidden: !view.textbook_dashed_hidden })}
        >
          <Eye size={15} aria-hidden="true" />
          <span>Nét đứt</span>
        </button>

        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.solid_translucent}
          aria-label="Khối trong suốt"
          title="Bật/tắt mặt phẳng trong suốt"
          onClick={() => onUpdateView({ solid_translucent: !view.solid_translucent })}
        >
          <Box size={15} aria-hidden="true" />
          <span>Mặt</span>
        </button>

        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.show_labels}
          aria-label="Nhãn đỉnh"
          title="Hiện/ẩn nhãn đỉnh và điểm đặc biệt"
          onClick={() => onUpdateView({ show_labels: !view.show_labels })}
        >
          <Tag size={15} aria-hidden="true" />
        </button>

        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.show_measurements}
          aria-label="Số đo cạnh"
          title="Hiện/ẩn độ dài cạnh"
          onClick={() => onUpdateView({ show_measurements: !view.show_measurements })}
        >
          <Ruler size={15} aria-hidden="true" />
        </button>

        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.show_axes}
          aria-label="Trục tọa độ"
          title="Hiện/ẩn hệ trục tọa độ"
          onClick={() => onUpdateView({ show_axes: !view.show_axes })}
        >
          <Compass size={15} aria-hidden="true" />
        </button>
      </div>

      <span role="separator" aria-orientation="vertical" className="toolbar-sep" />

      <div role="group" aria-label="Trình chiếu" className="toolbar-group">
        <button
          type="button"
          className="tb-btn"
          aria-pressed={view.projector_mode}
          aria-label="Chế độ trình chiếu sạch"
          title="Chế độ trình chiếu sạch (phím P)"
          onClick={() => onUpdateView({ projector_mode: !view.projector_mode })}
        >
          <Maximize2 size={15} aria-hidden="true" />
          <span>Trình chiếu</span>
        </button>
      </div>
    </div>
  );
}
