"use client";
import { useState, useRef, FormEvent, KeyboardEvent } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
}

export default function ChatInput({ onSend, disabled }: ChatInputProps) {
  const [input, setInput] = useState("");
  const [uploadedFile, setUploadedFile] = useState<{ filename: string; filepath: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleSubmit = (e?: FormEvent) => {
    e?.preventDefault();
    let trimmed = input.trim();
    if (!trimmed && !uploadedFile) return;
    if (uploadedFile) {
      trimmed = `${trimmed} [上传文件: ${uploadedFile.filepath}]`;
    }
    if (!trimmed && uploadedFile) {
      trimmed = `创建文档，使用上传的文件 ${uploadedFile.filename}`;
    }
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setInput("");
    setUploadedFile(null);
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(`${API_BASE}/api/chat/upload`, { method: "POST", body: formData });
      const data = await res.json();
      setUploadedFile({ filename: data.filename, filepath: data.filepath });
    } catch (err) {
      console.error("Upload failed", err);
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const triggerUpload = () => {
    fileInputRef.current?.click();
  };

  return (
    <form onSubmit={handleSubmit} className="border-t bg-white p-4">
      <div className="mx-auto flex max-w-3xl flex-col gap-2">
        {uploadedFile && (
          <div className="flex items-center gap-2 rounded-lg bg-blue-50 px-3 py-2 text-sm text-blue-700">
            <span>📎</span>
            <span className="flex-1 truncate">{uploadedFile.filename}</span>
            <button
              type="button"
              onClick={() => setUploadedFile(null)}
              className="text-blue-400 hover:text-blue-600"
            >
              ✕
            </button>
          </div>
        )}
        <div className="flex gap-3">
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            onChange={handleFileSelect}
          />
          <button
            type="button"
            onClick={triggerUpload}
            disabled={disabled || uploading}
            className="flex shrink-0 items-center self-end rounded-lg border border-gray-300 bg-white px-3 py-3 text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-50"
            title="上传文件"
          >
            {uploading ? "⏳" : "📎"}
          </button>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              if (textareaRef.current) {
                textareaRef.current.style.height = "auto";
                textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
              }
            }}
            onKeyDown={handleKeyDown}
            placeholder="Ask your knowledge base..."
            rows={1}
            disabled={disabled}
            className="max-h-48 flex-1 resize-none rounded-lg border border-gray-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={disabled || (!input.trim() && !uploadedFile)}
            className="flex shrink-0 items-center self-end rounded-lg bg-blue-600 px-5 py-3 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {disabled ? "..." : "Send"}
          </button>
        </div>
      </div>
    </form>
  );
}
