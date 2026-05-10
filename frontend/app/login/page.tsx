"use client";
import { Suspense, useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { login } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";
import { getWeComLoginUrl } from "@/lib/wecom-auth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function LoginForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [wecomLoading, setWecomLoading] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();
  const searchParams = useSearchParams();

  useEffect(() => {
    const wecomError = searchParams.get("wecom_error");
    if (wecomError) {
      setError(decodeURIComponent(wecomError));
    }
    // If returning from WeCom callback with a session cookie, AuthContext will
    // detect it via /api/auth/me on the next render cycle.
  }, [searchParams]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(username, password);
      await refresh();
      router.push("/chat");
    } catch (err: any) {
      setError(err.message || "登录失败");
    } finally {
      setLoading(false);
    }
  };

  const handleWeComLogin = () => {
    // Direct browser redirect avoids CORS issues with 307 responses
    window.location.href = `${API_BASE}/api/auth/wecom/login?redirect=${encodeURIComponent("/chat")}`;
  };

  return (
    <form onSubmit={handleSubmit} className="bg-white p-8 rounded-lg shadow-md w-full max-w-sm">
      <h1 className="text-xl font-bold mb-6 text-center">登录</h1>
      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}
      <input
        type="text"
        placeholder="用户名"
        value={username}
        onChange={(e) => setUsername(e.target.value)}
        className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
        required
      />
      <input
        type="password"
        placeholder="密码"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="w-full border border-gray-300 rounded px-3 py-2 mb-4 text-sm"
        required
      />
      <button
        type="submit"
        disabled={loading}
        className="w-full bg-blue-600 text-white py-2 rounded text-sm hover:bg-blue-700 disabled:opacity-50"
      >
        {loading ? "登录中..." : "登录"}
      </button>
      <div className="mt-4 border-t border-gray-200 pt-4">
        <button
          type="button"
          disabled={wecomLoading}
          onClick={handleWeComLogin}
          className="w-full bg-green-600 text-white py-2 rounded text-sm hover:bg-green-700 disabled:opacity-50 flex items-center justify-center gap-2"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />
          </svg>
          {wecomLoading ? "跳转中..." : "企业微信登录"}
        </button>
      </div>
    </form>
  );
}

export default function LoginPage() {
  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <Suspense fallback={<div className="text-gray-500 text-sm">加载中...</div>}>
        <LoginForm />
      </Suspense>
    </div>
  );
}
