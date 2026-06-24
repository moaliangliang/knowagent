import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || (
  typeof window !== "undefined" && window.location.host === "localhost:3000"
    ? "http://localhost:8000"
    : ""
);

export interface Document {
  id: string;
  filename: string;
  status: string;
  permission: string;
  folder_path: string;
  group_ids: string[];
  created_at: string;
}

export interface FolderListResponse {
  folders: string[];
}

export async function sendMessage(message: string, conversationId?: string): Promise<Response> {
  const response = await fetchWithTimeout(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    credentials: "include",
  });

  if (!response.ok) throw new Error(await extractError(response));
  return response;
}

export async function uploadDocument(file: File, permission = "public", groupIds = "", folder = ""): Promise<Document> {
  const formData = new FormData();
  formData.append("file", file);

  const params = new URLSearchParams({ permission, group_ids: groupIds, folder });
  const response = await fetchWithTimeout(`${API_BASE}/api/documents/upload?${params}`, {
    method: "POST",
    body: formData,
    credentials: "include",
  });

  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}

export async function listDocuments(folder = "", search = ""): Promise<Document[]> {
  const params = new URLSearchParams();
  if (folder) params.set("folder", folder);
  if (search) params.set("search", search);
  const qs = params.toString();
  const response = await fetchWithTimeout(`${API_BASE}/api/documents${qs ? `?${qs}` : ""}`, {
    credentials: "include",
  });
  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}

export async function deleteDocument(id: string): Promise<{ ok: boolean }> {
  const response = await fetchWithTimeout(`${API_BASE}/api/documents/${id}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}

export async function listDocumentFolders(): Promise<string[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/documents/folders`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  const data: FolderListResponse = await res.json();
  return data.folders;
}

export async function createDocumentFolder(name: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/documents/folders`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export interface AnalyticsSummary {
  period_days: number;
  total_conversations: number;
  recent_conversations: number;
  total_messages: number;
  recent_messages: number;
  total_feedback: number;
  helpful: number;
  not_helpful: number;
  helpful_rate: number;
  recent_helpful: number;
  recent_not_helpful: number;
  recent_helpful_rate: number;
  top_queries: { query: string; count: number }[];
  daily_active_conversations: number;
}

export interface FeedbackTrend {
  date: string;
  helpful: number;
  not_helpful: number;
  total: number;
}

export async function getAnalyticsSummary(days = 7): Promise<AnalyticsSummary> {
  const res = await fetchWithTimeout(
    `${API_BASE}/api/analytics/summary?days=${days}`,
    { credentials: "include" }
  );
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function getFeedbackTrend(days = 14): Promise<FeedbackTrend[]> {
  const res = await fetchWithTimeout(
    `${API_BASE}/api/analytics/feedback-trend?days=${days}`,
    { credentials: "include" }
  );
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function submitFeedback(messageId: string, feedback: "helpful" | "not_helpful"): Promise<void> {
  await fetchWithTimeout(`${API_BASE}/api/chat/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message_id: messageId, feedback }),
    credentials: "include",
  });
}

export async function reprocessDocument(id: string): Promise<Document> {
  const response = await fetchWithTimeout(`${API_BASE}/api/documents/${id}/reprocess`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}
