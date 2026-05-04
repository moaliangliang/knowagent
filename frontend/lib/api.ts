import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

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

  if (!response.ok) throw new Error(`Upload failed (${response.status})`);
  return response.json();
}

export async function listDocuments(folder = ""): Promise<Document[]> {
  const params = folder ? `?folder=${encodeURIComponent(folder)}` : "";
  const response = await fetchWithTimeout(`${API_BASE}/api/documents${params}`, {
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

export async function reprocessDocument(id: string): Promise<Document> {
  const response = await fetchWithTimeout(`${API_BASE}/api/documents/${id}/reprocess`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw new Error(await extractError(response));
  return response.json();
}
