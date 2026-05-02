const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Drawing {
  id: string;
  filename: string;
  drawing_number: string;
  drawing_name: string;
  has_bom: boolean;
  page_count: number;
  status: string;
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

export async function uploadDrawing(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/drawings/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error("Upload failed");
  return res.json();
}

export async function uploadBom(file: File): Promise<BomUploadResult> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/drawings/bom/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error("BOM upload failed");
  return res.json();
}

export async function listDrawings(): Promise<Drawing[]> {
  const res = await fetch(`${API_BASE}/api/drawings`);
  if (!res.ok) throw new Error("Failed to fetch drawings");
  return res.json();
}

export async function getDrawing(id: string): Promise<Drawing> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}`);
  if (!res.ok) throw new Error("Drawing not found");
  return res.json();
}

export async function getBom(id: string): Promise<BOMItem[]> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}/bom`);
  if (!res.ok) throw new Error("Failed to fetch BOM");
  return res.json();
}

export async function getBomTree(id: string): Promise<BOMItem[]> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}/bom/tree`);
  if (!res.ok) throw new Error("Failed to fetch BOM tree");
  return res.json();
}

export async function scanDrawings() {
  const res = await fetch(`${API_BASE}/api/drawings/scan`, { method: "POST" });
  if (!res.ok) throw new Error("Scan failed");
  return res.json();
}

export async function deleteDrawing(id: string) {
  const res = await fetch(`${API_BASE}/api/drawings/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Delete failed");
  return res.json();
}
