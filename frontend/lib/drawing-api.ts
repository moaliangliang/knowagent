import { fetchWithTimeout, extractError } from "./fetch-utils";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Drawing {
  id: string;
  filename: string;
  drawing_number: string;
  drawing_name: string;
  material_code: string;
  has_bom: boolean;
  page_count: number;
  status: string;
  folder_path: string;
  created_at: string;
}

export interface BOMItem {
  id: string;
  drawing_id: string;
  child_drawing_id: string | null;
  item_no: number;
  part_number: string;
  part_name: string;
  quantity: number;
  material: string;
  remark: string;
  level: number;
  has_child_drawing: boolean;
  children?: BOMItem[];
}

export interface BomUploadResult {
  total_items: number;
  matched: number;
  unmatched: number;
  items: {
    part_number: string;
    part_name: string;
    quantity: number;
    matched_drawing_id: string | null;
    matched_filename: string | null;
  }[];
}

export async function uploadDrawing(file: File, folder = "") {
  const formData = new FormData();
  formData.append("file", file);
  const params = folder ? `?folder=${encodeURIComponent(folder)}` : "";
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/upload${params}`, {
    method: "POST",
    credentials: "include",
    body: formData,
  });
  if (!res.ok) throw new Error(`Upload failed (${res.status})`);
  return res.json();
}

export async function uploadBom(file: File): Promise<BomUploadResult> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/bom/upload`, {
    method: "POST",
    credentials: "include",
    body: formData,
  });
  if (!res.ok) throw new Error(`BOM upload failed (${res.status})`);
  return res.json();
}

export async function listDrawings(folder = ""): Promise<Drawing[]> {
  const params = folder ? `?folder=${encodeURIComponent(folder)}` : "";
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings${params}`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function getDrawing(id: string): Promise<Drawing> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/${id}`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function getBom(id: string): Promise<BOMItem[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/${id}/bom`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function getBomTree(id: string): Promise<BOMItem[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/${id}/bom/tree`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function scanDrawings() {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/scan`, { method: "POST", credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function deleteDrawing(id: string) {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/${id}`, { method: "DELETE", credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  return res.json();
}

export async function listDrawingFolders(): Promise<string[]> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/folders`, { credentials: "include" });
  if (!res.ok) throw new Error(await extractError(res));
  const data = await res.json();
  return data.folders;
}

export async function createDrawingFolder(name: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/folders`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
}

export interface GenerateDrawingData {
  drawing_number: string;
  drawing_name: string;
  material?: string;
  scale?: string;
  weight?: string;
  sheet_total?: string;
  sheet_number?: string;
  drafter?: string;
  reviewer?: string;
  date?: string;
  review_date?: string;
  company_name?: string;
  bom_items?: {
    item_no: number | string;
    part_number: string;
    part_name: string;
    quantity: number | string;
    material?: string;
    remark?: string;
  }[];
}

export async function generateDrawingPdf(id: string): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/${id}/generate-pdf`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  const blob = await res.blob();
  downloadBlob(blob, `drawing-${id}.pdf`);
}

export async function generateCustomDrawing(data: GenerateDrawingData): Promise<void> {
  const res = await fetchWithTimeout(`${API_BASE}/api/drawings/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    credentials: "include",
  });
  if (!res.ok) throw new Error(await extractError(res));
  const blob = await res.blob();
  downloadBlob(blob, `${data.drawing_number || "drawing"}.pdf`);
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
