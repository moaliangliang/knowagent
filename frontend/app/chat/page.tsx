"use client";
import { useState, useRef, useEffect } from "react";
import ChatMessage from "@/components/ChatMessage";
import ChatInput from "@/components/ChatInput";
import { sendMessage } from "@/lib/api";
import { useAuth } from "@/lib/context/AuthContext";

interface Message {
  role: "user" | "assistant";
  content: string;
  messageId?: string;
  sources?: { tool: string; query: string }[];
}

const STATUS_STEPS = [
  "理解问题中",
  "搜索知识库",
  "整理信息中",
  "生成回答中",
];

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState<string>();
  const [statusIndex, setStatusIndex] = useState(0);
  const [thinking, setThinking] = useState(false);
  const [dots, setDots] = useState("");
  const statusTimerRef = useRef<ReturnType<typeof setInterval>>();
  const dotsTimerRef = useRef<ReturnType<typeof setTimeout>>();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!thinking) {
      setDots("");
      return;
    }
    const frames = ["", ".", ". .", ". . ."];
    let i = 0;
    dotsTimerRef.current = setTimeout(function tick() {
      i = (i + 1) % frames.length;
      setDots(frames[i]);
      dotsTimerRef.current = setTimeout(tick, 500);
    }, 500);
    return () => {
      if (dotsTimerRef.current) clearTimeout(dotsTimerRef.current);
    };
  }, [thinking]);

  const startStatusCycle = () => {
    setThinking(true);
    setStatusIndex(0);
    statusTimerRef.current = setInterval(() => {
      setStatusIndex((prev) => (prev + 1) % STATUS_STEPS.length);
    }, 3000);
  };

  const stopStatusCycle = () => {
    setThinking(false);
    if (statusTimerRef.current) {
      clearInterval(statusTimerRef.current);
      statusTimerRef.current = undefined;
    }
    if (dotsTimerRef.current) {
      clearTimeout(dotsTimerRef.current);
      dotsTimerRef.current = undefined;
    }
  };

  const handleSend = async (text: string) => {
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);
    startStatusCycle();

    try {
      const response = await sendMessage(text, conversationId);
      const reader = response.body?.getReader();
      if (!reader) return;

      const decoder = new TextDecoder();
      let assistantContent = "";
      let currentEvent = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value);
        const lines = chunk.split("\n");

        for (const rawLine of lines) {
          const line = rawLine.replace("\r", "");
          if (line.startsWith("event: ")) {
            currentEvent = line.slice(7);
            continue;
          }
          if (!line.startsWith("data: ")) continue;
          const data = line.slice(6);

          if (currentEvent === "done") {
            try {
              const parsed = JSON.parse(data);
              if (parsed.conversation_id) {
                setConversationId(parsed.conversation_id);
              }
              if (parsed.message_id) {
                // 给最后一条 assistant 消息补上 messageId
                setMessages((prev) => {
                  const updated = [...prev];
                  for (let i = updated.length - 1; i >= 0; i--) {
                    if (updated[i].role === "assistant" && !updated[i].messageId) {
                      updated[i] = { ...updated[i], messageId: parsed.message_id };
                      break;
                    }
                  }
                  return updated;
                });
              }
            } catch {
              console.error("Failed to parse done event:", data);
            }
            continue;
          }

          if (currentEvent === "error" && data.startsWith("{")) {
            try {
              const parsed = JSON.parse(data);
              if (parsed.error) {
                assistantContent = `错误: ${parsed.error}`;
                setMessages((prev) => [...prev, { role: "assistant", content: assistantContent }]);
              }
            } catch {
              console.error("Failed to parse error event:", data);
            }
            continue;
          }

          // Ignore non-token events (e.g. "thinking")
          if (currentEvent !== "token") continue;

          // Token event: append to assistant content (preserve newlines between data: lines)
          assistantContent += data + "\n";
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            if (last?.role === "assistant") {
              last.content = assistantContent;
            } else {
              updated.push({ role: "assistant", content: assistantContent });
            }
            return [...updated];
          });
        }
      }

      // Ensure final message added
      if (assistantContent) {
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (last?.role === "assistant" && last.content === assistantContent) return prev;
          return [...prev, { role: "assistant", content: assistantContent }];
        });
      }
    } catch (err) {
      console.error("Chat error:", err);
      setMessages(prev => [...prev, {
        role: "assistant",
        content: `错误: 网络连接失败，请检查后端服务是否运行。`,
      }]);
    } finally {
      setLoading(false);
    }
  };

  const { user } = useAuth();

  return (
    <div className="flex h-screen flex-col">
      <header className="border-b bg-white px-4 py-3">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-semibold text-gray-900">KnowAgent · 知行</h1>
          {messages.length > 30 && (
            <div className="text-xs text-amber-600 bg-amber-50 px-3 py-1 rounded">
              ⚠️ 对话超过30轮，新开标签页效果更佳
            </div>
          )}
          {user && (
            <span className="text-sm text-gray-500">
              你好，{user.display_name || user.username}
            </span>
          )}
        </div>
      </header>

      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center">
            <div className="max-w-md text-center">
              <div className="mb-6 inline-flex h-16 w-16 items-center justify-center rounded-2xl bg-blue-100">
                <span className="text-3xl">🤖</span>
              </div>
              <h2 className="mb-2 text-xl font-semibold text-gray-900">
                欢迎使用 KnowAgent · 知行
              </h2>
              <p className="mb-6 text-sm text-gray-500">
                我是你的企业知识助手，可以帮你查找内部资料、解释流程、分析文档。
              </p>

              <div className="mb-6 space-y-3 text-left">
                <div className="cursor-pointer rounded-lg border border-gray-100 bg-gray-50 p-3 transition-colors hover:bg-gray-100" onClick={() => handleSend("M8螺栓的物料编码是什么？")}>
                  <p className="text-xs font-medium text-gray-700">📄 查规范</p>
                  <p className="text-sm text-gray-500">"M8螺栓的物料编码是什么？"</p>
                </div>
                <div className="cursor-pointer rounded-lg border border-gray-100 bg-gray-50 p-3 transition-colors hover:bg-gray-100" onClick={() => handleSend("如何发起工程变更申请？")}>
                  <p className="text-xs font-medium text-gray-700">📋 查流程</p>
                  <p className="text-sm text-gray-500">"如何发起工程变更申请？"</p>
                </div>
                <div className="cursor-pointer rounded-lg border border-gray-100 bg-gray-50 p-3 transition-colors hover:bg-gray-100" onClick={() => handleSend("创建新物料的步骤是什么？")}>
                  <p className="text-xs font-medium text-gray-700">🔧 查操作</p>
                  <p className="text-sm text-gray-500">"创建新物料的步骤是什么？"</p>
                </div>
                <div className="cursor-pointer rounded-lg border border-gray-100 bg-gray-50 p-3 transition-colors hover:bg-gray-100" onClick={() => handleSend("在Windchill中创建一个技术文档，名称为技术规范说明书")}>
                  <p className="text-xs font-medium text-gray-700">📝 创文档</p>
                  <p className="text-sm text-gray-500">"在 Windchill 中创建技术文档"</p>
                </div>
              </div>

              <p className="text-xs text-gray-400">
                也可以先让管理员到"文档管理"上传资料，我就能回答更多问题。
              </p>
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <ChatMessage key={i} role={msg.role} content={msg.content} messageId={msg.messageId} sources={msg.sources} />
        ))}
        <div ref={bottomRef} />
      </div>

      {loading && (
        <div className="flex items-center gap-2 border-t border-gray-100 bg-gray-50/80 px-4 py-3">
          <div className="flex items-center gap-2 text-sm text-gray-500">
            <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-blue-500" />
            <span>{STATUS_STEPS[statusIndex]}</span>
            <span className="w-8 text-left">{dots}</span>
          </div>
        </div>
      )}
      <ChatInput onSend={handleSend} disabled={loading} />
    </div>
  );
}
