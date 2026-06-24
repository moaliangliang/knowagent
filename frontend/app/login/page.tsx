"use client";
import { Suspense, useState, useEffect, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { login } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const FEATURES = [
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
      </svg>
    ),
    title: "智能问答",
    desc: "基于 RAG 技术，对 Windchill 知识库进行语义检索和智能问答，支持多轮对话。",
  },
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
    ),
    title: "知识管理",
    desc: "上传和管理 PLM 相关文档，自动分块、向量化存储，构建企业知识库。",
  },
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
      </svg>
    ),
    title: "图纸识别",
    desc: "上传工程图纸 PDF，自动解析标题栏和 BOM 表，提取物料明细。",
  },
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
      </svg>
    ),
    title: "Windchill 集成",
    desc: "通过 OData API 查询物料、BOM、文档、变更单、工作流等 Windchill 数据。",
  },
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
      </svg>
    ),
    title: "数据分析",
    desc: "系统使用分析看板，查看热门查询、用户活跃度、反馈趋势等运营数据。",
  },
  {
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
      </svg>
    ),
    title: "权限管理",
    desc: "基于用户组的文档权限控制，支持普通用户/管理员分级访问。",
  },
];

function LoginForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();
  const searchParams = useSearchParams();

  useEffect(() => {
    const wecomError = searchParams.get("wecom_error");
    if (wecomError) {
      setError(decodeURIComponent(wecomError));
    }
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
    window.location.href = `${API_BASE}/api/auth/wecom/login?redirect=${encodeURIComponent("/chat")}`;
  };

  return (
    <form onSubmit={handleSubmit} className="w-full max-w-sm">
      <h2 className="text-xl font-semibold text-gray-900 mb-1">登录到知行</h2>
      <p className="text-sm text-gray-500 mb-6">输入您的账号密码开始使用</p>

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">用户名</label>
          <input
            type="text"
            placeholder="请输入用户名"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm placeholder-gray-400 focus:border-blue-500 focus:ring-1 focus:ring-blue-500 outline-none transition"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">密码</label>
          <input
            type="password"
            placeholder="请输入密码"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm placeholder-gray-400 focus:border-blue-500 focus:ring-1 focus:ring-blue-500 outline-none transition"
            required
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-lg bg-gradient-to-r from-blue-600 to-blue-700 text-white py-2.5 text-sm font-medium hover:from-blue-700 hover:to-blue-800 disabled:opacity-50 transition shadow-sm"
        >
          {loading ? "登录中..." : "登录"}
        </button>

        <div className="relative my-4">
          <div className="absolute inset-0 flex items-center">
            <div className="w-full border-t border-gray-200" />
          </div>
          <div className="relative flex justify-center text-sm">
            <span className="bg-white px-2 text-gray-400">或</span>
          </div>
        </div>

        <button
          type="button"
          onClick={handleWeComLogin}
          className="w-full rounded-lg border border-gray-300 text-gray-700 py-2.5 text-sm font-medium hover:bg-gray-50 transition flex items-center justify-center gap-2"
        >
          <svg className="w-4 h-4 text-green-600" fill="currentColor" viewBox="0 0 24 24">
            <path d="M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 01.213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 00.167-.054l1.903-1.114a.864.864 0 01.717-.098 10.16 10.16 0 002.837.403c.276 0 .543-.027.811-.05-.857-2.578.157-4.972 1.932-6.446 1.703-1.415 3.882-1.98 5.853-1.838-.576-3.583-4.196-6.348-8.596-6.348zM5.785 5.991c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 01-1.162 1.178A1.17 1.17 0 014.623 7.17c0-.651.52-1.18 1.162-1.18zm5.813 0c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 01-1.162 1.178 1.17 1.17 0 01-1.162-1.178c0-.651.52-1.18 1.162-1.18zm5.34 2.867c-1.797-.052-3.746.512-5.28 1.786-1.72 1.428-2.687 3.72-1.78 6.22.942 2.453 3.666 4.229 6.884 4.229.826 0 1.622-.12 2.361-.336a.722.722 0 01.598.082l1.584.926a.272.272 0 00.14.045c.134 0 .241-.11.241-.245 0-.06-.024-.12-.04-.178l-.325-1.233a.492.492 0 01.178-.553C23.028 18.333 24 16.592 24 14.628c0-3.386-3.236-6.118-7.062-5.77zm-2.18 2.453c.535 0 .969.44.969.982a.976.976 0 01-.969.983.976.976 0 01-.969-.983c0-.542.434-.982.97-.982zm4.36 0c.535 0 .969.44.969.982a.976.976 0 01-.969.983.976.976 0 01-.969-.983c0-.542.434-.982.97-.982z"/>
          </svg>
          企业微信登录
        </button>
      </div>
    </form>
  );
}

export default function WelcomePage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  // If already logged in, redirect to chat
  useEffect(() => {
    if (!loading && user) {
      router.push("/chat");
    }
  }, [user, loading, router]);

  if (loading || user) {
    return (
      <div className="flex items-center justify-center min-h-[50vh]">
        <div className="text-gray-400 text-sm">加载中...</div>
      </div>
    );
  }

  return (
    <div className="-mx-4 -mt-4">
      {/* ── Hero Section ── */}
      <section className="relative overflow-hidden bg-gradient-to-br from-blue-600 via-blue-700 to-indigo-900 text-white">
        <div className="absolute inset-0 opacity-10">
          <svg className="w-full h-full" viewBox="0 0 800 600" preserveAspectRatio="none">
            <defs>
              <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                <path d="M 40 0 L 0 0 0 40" fill="none" stroke="white" strokeWidth="0.5"/>
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#grid)"/>
          </svg>
        </div>

        <div className="relative max-w-5xl mx-auto px-4 py-20 md:py-28">
          <div className="flex flex-col items-center text-center">
            {/* Logo + Brand */}
            <div className="flex items-center gap-3 mb-6">
              <div className="w-14 h-14 rounded-2xl bg-white/15 backdrop-blur flex items-center justify-center shadow-lg">
                <svg viewBox="0 0 100 100" className="w-9 h-9">
                  <circle cx="50" cy="50" r="46" fill="rgba(255,255,255,0.25)"/>
                  <circle cx="50" cy="50" r="28" fill="none" stroke="white" strokeWidth="2.5"/>
                  <rect x="46" y="22" width="8" height="6" rx="2" fill="white"/>
                  <rect x="46" y="72" width="8" height="6" rx="2" fill="white"/>
                  <rect x="22" y="46" width="6" height="8" rx="2" fill="white"/>
                  <rect x="72" y="46" width="6" height="8" rx="2" fill="white"/>
                  <path d="M35 48l10-5 10 5v16l-10-5-10 5z" fill="rgba(255,255,255,0.9)"/>
                  <text x="50" y="88" text-anchor="middle" fontFamily="'PingFang SC','Microsoft YaHei',sans-serif" fontSize="8" fontWeight="700" fill="white">知行</text>
                </svg>
              </div>
              <div className="text-left">
                <h1 className="text-3xl md:text-4xl font-bold tracking-tight">知行</h1>
                <p className="text-blue-200 text-sm md:text-base">AI Knowledge Agent</p>
              </div>
            </div>

            <p className="text-lg md:text-xl text-blue-100 max-w-2xl mb-10 leading-relaxed">
              连接 Windchill PLM 与企业知识库，通过 AI 智能问答、图纸识别、数据分析，<br className="hidden md:block" />
              让工程知识触手可及。
            </p>

            {/* Feature highlights */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 w-full max-w-3xl mb-10">
              {[
                { num: "40+", label: "Windchill 知识文档" },
                { num: "RAG", label: "语义检索问答" },
                { num: "OData", label: "PLM 实时集成" },
              ].map((stat) => (
                <div key={stat.label} className="rounded-xl bg-white/10 backdrop-blur px-4 py-4">
                  <div className="text-xl font-bold">{stat.num}</div>
                  <div className="text-blue-200 text-sm">{stat.label}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Wave divider */}
        <div className="absolute bottom-0 left-0 right-0">
          <svg viewBox="0 0 1440 60" fill="none" className="w-full h-auto">
            <path d="M0 30Q360 60 720 30T1440 30V60H0V30Z" fill="#F9FAFB"/>
          </svg>
        </div>
      </section>

      {/* ── Content: Features + Login ── */}
      <section className="bg-gray-50 py-16">
        <div className="max-w-5xl mx-auto px-4">
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-10">
            {/* Features */}
            <div className="lg:col-span-3">
              <h2 className="text-xl font-semibold text-gray-900 mb-6">核心功能</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {FEATURES.map((f) => (
                  <div
                    key={f.title}
                    className="rounded-xl bg-white border border-gray-100 p-5 hover:shadow-md hover:border-blue-100 transition-all"
                  >
                    <div className="w-10 h-10 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center mb-3">
                      {f.icon}
                    </div>
                    <h3 className="font-medium text-gray-900 text-sm mb-1">{f.title}</h3>
                    <p className="text-xs text-gray-500 leading-relaxed">{f.desc}</p>
                  </div>
                ))}
              </div>
            </div>

            {/* Login Form */}
            <div className="lg:col-span-2">
              <div className="sticky top-20">
                <div className="rounded-xl bg-white border border-gray-100 shadow-sm p-6">
                  <Suspense fallback={<div className="text-gray-400 text-sm p-4">加载中...</div>}>
                    <LoginForm />
                  </Suspense>
                </div>

                {/* Quick tips */}
                <div className="mt-4 rounded-xl bg-blue-50 border border-blue-100 p-4">
                  <h4 className="text-sm font-medium text-blue-900 mb-2">💡 快速开始</h4>
                  <ul className="text-xs text-blue-700 space-y-1.5">
                    <li>• 管理员默认账号：<code className="bg-blue-100 px-1 rounded">admin</code> / <code className="bg-blue-100 px-1 rounded">admin123</code></li>
                    <li>• 在聊天中可直接询问 Windchill 相关问题</li>
                    <li>• 支持上传 PDF 文档和工程图纸进行解析</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="bg-white border-t border-gray-100 py-8">
        <div className="max-w-5xl mx-auto px-4 text-center text-sm text-gray-400">
          <p>KnowAgent 知行 &middot; Enterprise AI Knowledge Agent</p>
        </div>
      </footer>
    </div>
  );
}
