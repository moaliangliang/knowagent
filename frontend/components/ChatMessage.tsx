"use client";
import { clsx } from "clsx";
import MarkdownContent from "./MarkdownContent";

interface ChatMessageProps {
  role: "user" | "assistant";
  content: string;
  sources?: { tool: string; query: string }[];
}

export default function ChatMessage({ role, content, sources }: ChatMessageProps) {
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
          {sources && sources.length > 0 && (
            <div className="mt-4 border-t border-gray-100 pt-2 text-xs italic text-gray-400">
              {sources.map((s, i) => (
                <p key={i}>来源: {s.query}</p>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
