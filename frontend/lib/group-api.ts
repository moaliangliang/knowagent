import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Group {
  id: string;
  name: string;
  description: string;
  member_count: number;
  created_at: string;
}

export async function listGroups(): Promise<Group[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function createGroup(name: string, description: string): Promise<Group> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description }),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function deleteGroup(id: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups/${id}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export async function listGroupMembers(groupId: string): Promise<{ id: string; username: string; display_name: string }[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups/${groupId}/members`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function addGroupMember(groupId: string, userId: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups/${groupId}/members?user_id=${userId}`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export async function removeGroupMember(groupId: string, userId: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/groups/${groupId}/members/${userId}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}
