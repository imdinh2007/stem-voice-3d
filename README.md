# STEM Voice 3D — Classroom Real-Time Voice-to-3D Math & Physics Engine

Real-time classroom visualization platform powered by **`openbmb/MiniCPM-o-5_5`** (INT4 audio-only mode on Google Colab Pro L4/A100) + a deterministic **SymPy / SciPy** solver + a **React / Three.js** classroom viewer with Vietnamese textbook dashed hidden edges (*nét đứt*).

## Architecture

```
Classroom Mic (Chrome) ──16kHz PCM──▶ /ws/audio ──▶ MiniCPM-o 5.5 (INT4 audio-only)
                                                          │
                                                    JSON Tool Calls
                                                          ▼
                                               Headless FastAPI Engine
                                    (SciPy 3D Solver · SymPy Graphs · Physics)
                                                          │
                                               SceneState JSON Diffs
                                                          ▼
Browser 3D Viewer (60 FPS Three.js) ◀── /ws/scene ──▶ OBS / Custom Headless Clients
```

- **Headless by design:** Subscribe any client to `ws://<host>:8000/ws/scene` or automate via `POST /api/command` & `POST /api/tool`.
- **Single-URL Colab deployment:** FastAPI serves the compiled viewer (`frontend/dist`) and APIs over one HTTPS Cloudflare Tunnel URL (enabling browser microphone access with zero setup on classroom PCs).

## Quickstart (Local Dev & Testing — No GPU Required)

### 1. Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend
```bash
cd frontend
npm install
npm run build   # Builds frontend/dist served directly by FastAPI at http://localhost:8000
# Or run dev server with hot reload at http://localhost:5173:
npm run dev
```

### 3. Run Backend Tests
```bash
cd backend
PYTHONPATH=. .venv/bin/pytest tests -v
```

## Google Colab Pro (L4 24GB / A100 40GB+)

1. Open [colab/stem_voice_3d_colab.ipynb](colab/stem_voice_3d_colab.ipynb) in Google Colab Pro.
2. Select **L4 (24GB)** or **A100 (40GB+)** runtime.
3. Upload this folder (including the built `frontend/dist`) to `/content/stem-voice-3d`.
4. Run cells 1–5 to start `MiniCPM-o-5_5` in **INT4 audio-only mode** (vision & TTS disabled to fit comfortably in 24GB VRAM) + FastAPI + Cloudflare Tunnel.
5. Open the printed `https://*.trycloudflare.com` URL on the classroom projector PC.

## Example Vietnamese / English STEM Voice Commands

- **3D Solid Geometry (Progressive Exact Constraint Solver):**
  - `"Cho hình tứ diện S.ABCD với độ dài cạnh SA = 6 cm, SB = 2 cm"` (auto-promotes 5-vertex `S.ABCD` to square pyramid + exact `SA=6, SB=2` solving)
  - `"Cho hình chóp S.ABCD đáy là hình vuông cạnh 4, SA vuông góc với đáy, chiều cao 5"`
  - `"M là trung điểm SB"`, `"N là trung điểm SC"`, `"P là trung điểm SD"`, `"Vẽ thiết diện qua M, N, P"`
  - `"Đổi SA = 8"`, `"Bật/tắt nét đứt"`
- **2D / 3D Coordinate Axes & Function Graphs:**
  - `"Vẽ trục x, y, z"` / `"Vẽ trục Oxy"`
  - `"Vẽ đồ thị y = 2x^2 + 4x + 6"` (auto-computes vertex `(-1, 4)`, roots, intercept, and 1–2–5 tick scaling)
  - `"Vẽ z = sin(x)*cos(y)"`
  - `"Vẽ vectơ u = (2, 3, 1)"`
- **Physics Simulations:**
  - `"Ném xiên v0 = 20 góc 45 độ"`
  - `"Hợp lực F1 = 10 góc 0, F2 = 8 góc 60"`
  - `"Sóng cơ biên độ 1.5 bước sóng 4 tần số 1"`
  - `"Thấu kính hội tụ tiêu cự f = 15 vật cách 25"`
  - `"Điện trường hai điện tích trái dấu"`
- **Classroom Controls:**
  - `"Hoàn tác"` / `"Làm lại"` / `"Xóa bảng"` / `"Trình chiếu"` (or hotkey `P`)
  - **Smart Ambient mode** ignores casual classroom chatter (e.g. `"Các em mở sách trang 12 ra nhé"`).

## Headless API Contract

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/health` | `GET` | Health, active `model_backend`, WS subscriber count |
| `/api/scene` | `GET` | Full declarative `SceneState` JSON |
| `/api/command` | `POST` | `{ "text": "...", "ambient_mode": false }` |
| `/api/tool` | `POST` | Direct `{ "name": "...", "arguments": {...} }` execution |
| `/api/parameter` | `POST` | Live slider update `{ "parameter_id": "...", "value": 6.0 }` |
| `/api/view` | `POST` | Toggle *nét đứt*, translucent fill, labels, axes, projector mode |
| `/api/undo`, `/api/redo`, `/api/clear` | `POST` | History & board controls |
| `/ws/scene` | `WS` | Real-time broadcast of `scene_update`, `toast`, `transcript` |
| `/ws/audio` | `WS` | Binary 16kHz Int16 PCM stream into `MiniCPM-o-5_5` audio-only session |
