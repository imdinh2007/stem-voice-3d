import { useState } from "react";
import { Send } from "lucide-react";

interface Props {
  transcript: string;
  onSubmit: (text: string) => void;
}

const DEMO_PROMPTS = [
  { label: "Tứ diện S.ABCD (SA=6, SB=2)", text: "Cho hình tứ diện S.ABCD với độ dài cạnh SA = 6 cm, SB = 2 cm" },
  { label: "Chóp S.ABCD vuông góc", text: "Cho hình chóp S.ABCD đáy là hình vuông cạnh 4, SA vuông góc với đáy, chiều cao 5" },
  { label: "Đồ thị y = 2x² + 4x + 6", text: "Vẽ đồ thị y = 2x^2 + 4x + 6" },
  { label: "Trục Oxyz", text: "Vẽ trục x, y, z" },
  { label: "Mặt 3D z = sin(x)cos(y)", text: "Vẽ z = sin(x)*cos(y)" },
  { label: "Ném xiên v₀=20, 45°", text: "Ném xiên v0 = 20 góc 45 độ" },
  { label: "Hợp lực F₁, F₂", text: "Hợp lực F1 = 10 góc 0, F2 = 8 góc 60" },
  { label: "Thấu kính hội tụ", text: "Thấu kính hội tụ tiêu cự f = 15 vật cách 25" },
  { label: "Điện trường 3D", text: "Điện trường hai điện tích trái dấu" },
];

export function CommandBar({ transcript, onSubmit }: Props) {
  const [text, setText] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    onSubmit(text.trim());
    setText("");
  };

  return (
    <div className="bottom-hud">
      {transcript && (
        <div className="transcript-bar" aria-live="polite">
          <span>🎙️ </span>
          <span>{transcript}</span>
        </div>
      )}

      <div className="demo-chips" aria-label="Ví dụ nhanh">
        {DEMO_PROMPTS.map((item) => (
          <button
            key={item.label}
            type="button"
            className="demo-chip"
            onClick={() => onSubmit(item.text)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <form className="command-form" onSubmit={handleSubmit}>
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder='Nhập hoặc nói: "Cho hình tứ diện S.ABCD với SA = 6 cm, SB = 2 cm" / "Vẽ đồ thị y = 2x^2 + 4x + 6"'
          aria-label="Lệnh Toán học hoặc Vật lý"
        />
        <button type="submit" className="send-btn">
          <Send size={15} aria-hidden="true" />
          <span>Vẽ</span>
        </button>
      </form>
    </div>
  );
}
