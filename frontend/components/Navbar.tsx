"use client";
import Link from "next/link";
import { useAuth } from "@/lib/context/AuthContext";

export default function Navbar() {
  const { user, loading, logout } = useAuth();

  return (
    <nav className="bg-white border-b border-gray-200 px-4 py-2 flex items-center justify-between">
      <div className="flex items-center gap-6">
        <Link href="/" className="flex items-center gap-2">
          <img src="/logo.svg" alt="知行" className="h-7" />
        </Link>
        <Link href="/chat" className="text-sm text-gray-600 hover:text-gray-900">
          聊天
        </Link>
        <Link href="/admin" className="text-sm text-gray-600 hover:text-gray-900">
          文档管理
        </Link>
        <Link href="/drawings" className="text-sm text-gray-600 hover:text-gray-900">
          图纸管理
        </Link>
        {user?.role === "admin" && (
          <>
            <Link
              href="/admin/users"
              className="text-sm text-gray-600 hover:text-gray-900"
            >
              用户管理
            </Link>
            <Link
              href="/admin/groups"
              className="text-sm text-gray-600 hover:text-gray-900"
            >
              用户组管理
            </Link>
            <Link
              href="/admin/organizations"
              className="text-sm text-gray-600 hover:text-gray-900"
            >
              组织架构
            </Link>
            <Link
              href="/admin/analytics"
              className="text-sm text-gray-600 hover:text-gray-900"
            >
              分析看板
            </Link>
            <Link
              href="/admin/approvals"
              className="text-sm text-gray-600 hover:text-gray-900"
            >
              审批管理
            </Link>
          </>
        )}
      </div>
      <div className="flex items-center gap-3">
        {loading ? (
          <span className="text-sm text-gray-400">加载中...</span>
        ) : user ? (
          <>
            <span className="text-sm text-gray-700">
              {user.display_name || user.username}
              <span className="ml-1 text-xs text-gray-400">
                ({user.role === "admin" ? "管理员" : "用户"})
              </span>
            </span>
            <button
              onClick={logout}
              className="text-sm text-red-500 hover:text-red-700"
            >
              退出
            </button>
          </>
        ) : (
          <Link
            href="/login"
            className="text-sm text-blue-600 hover:text-blue-800"
          >
            登录
          </Link>
        )}
      </div>
    </nav>
  );
}
