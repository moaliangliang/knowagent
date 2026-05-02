import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Document {
  id: string;
  filename: string;
  status: string;
  created_at: string;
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

export async function uploadDocument(file: File): Promise<Document> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetchWithTimeout(`${API_BASE}/api/documents/upload`, {
    method: "POST",
    body: formData,
    credentials: "include",
  });

  if (!response.ok) throw new Error(`Upload failed (${response.status})`);
  return response.json();
}

export async function listDocuments(): Promise<Document[]> {
  const response = await fetchWithTimeout(`${API_BASE}/api/documents`, {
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

export async function reprocessDocument(id: string): Promise<Document> {
  const response = await fetchWithTimeout(`${API_BASE}/api/documents/${id}/reprocess`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}
