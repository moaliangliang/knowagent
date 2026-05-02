const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Document {
  id: string;
  filename: string;
  status: string;
  created_at: string;
}

export async function sendMessage(message: string, conversationId?: string): Promise<Response> {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    credentials: "include",
  });

  if (!response.ok) throw new Error("Failed to send message");
  return response;
}

export async function uploadDocument(file: File): Promise<Document> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE}/api/documents/upload`, {
    method: "POST",
    body: formData,
    credentials: "include",
  });

  if (!response.ok) throw new Error("Upload failed");
  return response.json();
}

export async function listDocuments(): Promise<Document[]> {
  const response = await fetch(`${API_BASE}/api/documents`, {
    credentials: "include",
  });
  if (!response.ok) throw new Error("Failed to fetch documents");
  return response.json();
}

export async function deleteDocument(id: string): Promise<{ ok: boolean }> {
  const response = await fetch(`${API_BASE}/api/documents/${id}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!response.ok) throw new Error("Failed to delete document");
  return response.json();
}

export async function reprocessDocument(id: string): Promise<Document> {
  const response = await fetch(`${API_BASE}/api/documents/${id}/reprocess`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw new Error("Failed to reprocess document");
  return response.json();
}
