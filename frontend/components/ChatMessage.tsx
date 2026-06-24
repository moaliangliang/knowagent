"use client";
import { useState } from "react";
import { clsx } from "clsx";
import MarkdownContent from "./MarkdownContent";
import { submitFeedback } from "@/lib/api";

interface ChatMessageProps {
  role: "user" | "assistant";
  content: string;
  messageId?: string;
  sources?: { tool: string; query: string }[];
}

export default function ChatMessage({ role, content, messageId, sources }: ChatMessageProps) {
  const [feedback, setFeedback] = useState<"helpful" | "not_helpful" | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleFeedback = async (type: "helpful" | "not_helpful") => {
    if (submitting || !messageId) return;
    setSubmitting(true);
    try {
      await submitFeedback(messageId, type);
      setFeedback(type);
    } catch {
      // 静默失败
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className={clsx(
        "flex w-full gap-3 py-4",
        role === "assistant" ? "bg-white" : "bg-gray-50"
      )}
    >
      <div className="mx-auto flex w-full max-w-3xl gap-4 px-4">
        <div
          className={clsx(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold text-white",
            role === "assistant" ? "bg-blue-600" : "bg-gray-600"
          )}
        >
          {role === "assistant" ? "AI" : "U"}
        </div>
        <div className="flex-1 text-left">
          {role === "assistant" ? (
            <MarkdownContent content={content} />
          ) : (
            <p className="whitespace-pre-wrap text-sm leading-7 text-gray-800">{content}</p>
          )}

          {/* 来源引用 */}
          {sources && sources.length > 0 && (
            <div className="mt-4 border-t border-gray-100 pt-2 text-xs italic text-gray-400">
              {sources.map((s, i) => (
                <p key={i}>来源: {s.query}</p>
              ))}
            </div>
          )}

          {/* 反馈按钮 — 仅 AI 回答显示 */}
          {role === "assistant" && messageId && (
            <div className="mt-3 flex items-center gap-3">
              <span className="text-xs text-gray-400">这个回答有帮助吗？</span>

              {/* 有用 */}
              <button
                onClick={() => handleFeedback("helpful")}
                disabled={submitting}
                className={clsx(
                  "flex items-center gap-1 rounded px-2 py-1 text-xs transition-colors",
                  feedback === "helpful"
                    ? "bg-green-100 text-green-700"
                    : "text-gray-400 hover:text-green-600"
                )}
              >
                <span>👍</span>
                <span>有帮助</span>
              </button>

              {/* 没用 */}
              <button
                onClick={() => handleFeedback("not_helpful")}
                disabled={submitting}
                className={clsx(
                  "flex items-center gap-1 rounded px-2 py-1 text-xs transition-colors",
                  feedback === "not_helpful"
                    ? "bg-red-100 text-red-700"
                    : "text-gray-400 hover:text-red-600"
                )}
              >
                <span>👎</span>
                <span>没帮助</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
