const TIMEOUT_MS = 120_000;

export async function fetchWithTimeout(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(input, { ...init, signal: controller.signal });
    return response;
  } finally {
    clearTimeout(timeout);
  }
}

export async function extractError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    return (data as any).detail || (data as any).message || `请求失败 (${res.status})`;
  } catch {
    return `请求失败 (${res.status})`;
  }
}
