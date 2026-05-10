const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function getWeComLoginUrl(redirect = "/chat"): Promise<string> {
  const res = await fetch(
    `${API_BASE}/api/auth/wecom/login?redirect=${encodeURIComponent(redirect)}`,
    { redirect: "manual", credentials: "include" }
  );
  if (res.status === 501) {
    const body = await res.json();
    throw new Error(body.detail || "企业微信登录未配置");
  }
  // Return the redirect URL (Location header from 302)
  return res.headers.get("location") || "";
}

export async function bindWeCom(code: string): Promise<void> {
  const res = await fetch(
    `${API_BASE}/api/auth/wecom/bind?code=${encodeURIComponent(code)}`,
    { method: "POST", credentials: "include" }
  );
  if (!res.ok) {
    const body = await res.json();
    throw new Error(body.detail || "绑定失败");
  }
}
