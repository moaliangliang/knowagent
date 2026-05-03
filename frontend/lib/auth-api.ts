import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface User {
  id: string;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
  group_ids?: string[];
  org_id: string | null;
  org_name?: string;
  org_path?: string;
  created_at: string;
}

export async function login(username: string, password: string): Promise<{ user: User; token: string }> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function setPassword(token: string, password: string): Promise<{ user: User; token: string }> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/set-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function getMe(): Promise<User> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/me`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function logout(): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

// Admin API
export async function adminListUsers(): Promise<User[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/admin/users`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function adminCreateUser(data: { username: string; display_name?: string; role?: string; org_id?: string }): Promise<{ user: User; invite_link: string }> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/admin/users`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function adminUpdateUser(id: string, data: { display_name?: string; role?: string; is_active?: boolean; org_id?: string }): Promise<User> {
  const res = await fetchWithTimeout(`${API_BASE}/api/auth/admin/users/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}
