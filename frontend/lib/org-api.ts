import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface OrgNode {
  id: string;
  name: string;
  parent_id: string | null;
  description: string;
  children: OrgNode[];
}

export interface Organization {
  id: string;
  name: string;
  parent_id: string | null;
  parent_name: string | null;
  description: string;
  group_ids: string[];
  created_at: string;
}

export async function getOrgTree(): Promise<OrgNode[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations/tree`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function listOrganizations(): Promise<Organization[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function createOrganization(data: { name: string; parent_id?: string; description?: string }): Promise<Organization> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function deleteOrganization(id: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations/${id}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export async function getOrgGroups(orgId: string): Promise<{ id: string; name: string; description: string }[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations/${orgId}/groups`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function bindOrgGroup(orgId: string, groupId: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations/${orgId}/groups?group_id=${groupId}`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export async function unbindOrgGroup(orgId: string, groupId: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/organizations/${orgId}/groups/${groupId}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}
