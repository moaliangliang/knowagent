"use client";
import { useEffect, useState } from "react";
import DocumentList from "@/components/DocumentList";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AdminPage() {
  const [user, setUser] = useState<{ name?: string; email?: string } | null>();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API_BASE}/api/auth/me`, { credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="mx-auto flex max-w-3xl items-center justify-center px-4 py-20">
        <p className="text-gray-400">加载中...</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Knowledge Base</h1>
          <p className="mt-1 text-sm text-gray-500">
            Manage your enterprise knowledge documents
          </p>
        </div>
        {user ? (
          <div className="flex items-center gap-3">
            <span className="text-sm text-gray-500">{user.name || user.email}</span>
            <button
              onClick={() => {
                fetch(`${API_BASE}/api/auth/logout`, {
                  method: "POST",
                  credentials: "include",
                }).then(() => setUser(null));
              }}
              className="rounded-md bg-gray-100 px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-200"
            >
              退出
            </button>
          </div>
        ) : (
          <a
            href={`${API_BASE}/api/auth/login`}
            className="rounded-md bg-blue-600 px-4 py-1.5 text-sm text-white hover:bg-blue-700"
          >
            SSO 登录
          </a>
        )}
      </div>
      <DocumentList />
    </div>
  );
}
