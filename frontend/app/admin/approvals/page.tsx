"use client";

import { useEffect, useState, useCallback } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

// ── 类型定义 ──

interface ApprovalItem {
  request_id: string;
  tool_name: string;
  display_name: string;
  preview: string;
  user_id: string;
  user_name: string;
  created_at: string;
  mutation_type: string;
}

interface ToolStat {
  tool_name: string;
  display_name: string;
  total: number;
  approved: number;
  rejected: number;
  expired: number;
  avg_response_seconds: number | null;
  approval_rate: number;
}

interface UserStat {
  user_id: string;
  user_name: string;
  total: number;
  approved: number;
  rejected: number;
  avg_response_seconds: number | null;
  approval_rate: number;
}

interface TrendDay {
  day: string;
  total: number;
  approved: number;
  rejected: number;
  expired: number;
}

interface HourlyStat {
  hour: number;
  total: number;
}

interface ResponseDist {
  bucket: string;
  count: number;
}

interface AnalyticsData {
  overview: {
    pending: number;
    approved: number;
    rejected: number;
    expired: number;
    total: number;
    approval_rate: number;
    avg_response_seconds: number;
  };
  by_tool: ToolStat[];
  by_user: UserStat[];
  trend: TrendDay[];
  hourly: HourlyStat[];
  response_distribution: ResponseDist[];
  execution_success_rate: number;
}

// ── 常量 ──

const MUTATION_LABELS: Record<string, string> = {
  create: "创建", update: "修改", delete: "删除",
  approve: "审批", system: "系统", message: "消息",
};

const MUTATION_COLORS: Record<string, string> = {
  create: "bg-blue-100 text-blue-800",
  update: "bg-yellow-100 text-yellow-800",
  delete: "bg-red-100 text-red-800",
  approve: "bg-green-100 text-green-800",
  system: "bg-purple-100 text-purple-800",
  message: "bg-gray-100 text-gray-800",
};

// ── 工具函数 ──

function formatTime(isoStr: string) {
  if (!isoStr) return "";
  try { return new Date(isoStr).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }); }
  catch { return isoStr; }
}

function fmtSeconds(s: number | null): string {
  if (s === null || s === undefined) return "-";
  if (s < 60) return `${s}秒`;
  if (s < 3600) return `${Math.floor(s / 60)}分${s % 60}秒`;
  return `${Math.floor(s / 3600)}时${Math.floor((s % 3600) / 60)}分`;
}

function pct(value: number): string {
  return `${value}%`;
}

// ── 进度条组件 ──

function ProgressBar({ approved, rejected, expired, total }: { approved: number; rejected: number; expired: number; total: number }) {
  if (total === 0) return <div className="h-2 rounded-full bg-gray-100" />;
  const aw = (approved / total) * 100;
  const rw = (rejected / total) * 100;
  const ew = (expired / total) * 100;
  return (
    <div className="flex h-2 overflow-hidden rounded-full bg-gray-100">
      {aw > 0 && <div className="bg-green-500 transition-all" style={{ width: `${aw}%` }} title={`批准 ${approved}`} />}
      {rw > 0 && <div className="bg-red-400 transition-all" style={{ width: `${rw}%` }} title={`驳回 ${rejected}`} />}
      {ew > 0 && <div className="bg-yellow-400 transition-all" style={{ width: `${ew}%` }} title={`超时 ${expired}`} />}
    </div>
  );
}

// ── 简单柱状图 ──

function BarChart({ data, labelKey, valueKey, color, maxBar }: {
  data: any[];
  labelKey: string;
  valueKey: string;
  color: string;
  maxBar?: number;
}) {
  const max = Math.max(...data.map(d => d[valueKey]), 1);
  const items = maxBar ? data.slice(0, maxBar) : data;
  return (
    <div className="space-y-1">
      {items.map((d, i) => (
        <div key={i} className="flex items-center gap-2">
          <span className="w-24 truncate text-right text-xs text-gray-600" title={d[labelKey]}>
            {d[labelKey]}
          </span>
          <div className="flex-1">
            <div
              className={`${color} rounded-r py-0.5 text-right text-xs text-white`}
              style={{ width: `${(d[valueKey] / max) * 100}%`, minWidth: d[valueKey] > 0 ? '2rem' : '0' }}
            >
              {d[valueKey] > 0 && <span className="px-1">{d[valueKey]}</span>}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── 趋势折线图 ──

function TrendChart({ data }: { data: TrendDay[] }) {
  if (data.length === 0) return <p className="py-8 text-center text-sm text-gray-400">暂无趋势数据</p>;
  const maxVal = Math.max(...data.map(d => d.total), 1);
  const h = 120;
  const w = data.length * 40;
  const points = data.map((d, i) => {
    const x = i * 40 + 20;
    const y = h - (d.total / maxVal) * (h - 20) - 10;
    return `${x},${y}`;
  }).join(" ");
  return (
    <div className="relative" style={{ height: h + 30 }}>
      <svg viewBox={`0 0 ${w || 40} ${h + 30}`} className="w-full" style={{ height: h + 30 }}>
        <polyline points={points} fill="none" stroke="#3b82f6" strokeWidth="2" />
        {data.map((d, i) => {
          const x = i * 40 + 20;
          const y = h - (d.total / maxVal) * (h - 20) - 10;
          return (
            <g key={i}>
              <circle cx={x} cy={y} r="3" fill="#3b82f6" />
              <text x={x} y={h + 15} textAnchor="middle" className="text-xs fill-gray-400" fontSize="10">
                {d.day.slice(5)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// ── 小时热度图 ──

function HourlyChart({ data }: { data: HourlyStat[] }) {
  if (data.length === 0) return <p className="py-8 text-center text-sm text-gray-400">暂无数据</p>;
  const max = Math.max(...data.map(d => d.total), 1);
  return (
    <div className="flex items-end gap-0.5" style={{ height: 80 }}>
      {Array.from({ length: 24 }, (_, h) => {
        const found = data.find(d => d.hour === h);
        const val = found ? found.total : 0;
        const pct = (val / max) * 100;
        return (
          <div key={h} className="flex flex-1 flex-col items-center" title={`${h}时: ${val}次`}>
            <div
              className="w-full rounded-t bg-blue-500 transition-all"
              style={{ height: `${Math.max(pct, 1)}%`, minHeight: val > 0 ? '4px' : '1px', opacity: val > 0 ? 0.6 + 0.4 * pct / 100 : 0.1 }}
            />
          </div>
        );
      })}
    </div>
  );
}

// ── 配色 ──

const STATUS_COLORS: Record<string, string> = {
  approved: "text-green-600",
  rejected: "text-red-500",
  expired: "text-yellow-500",
  pending: "text-blue-500",
};

// ═══════════════════════════════════════════
// 主页面
// ═══════════════════════════════════════════

export default function ApprovalsAdminPage() {
  const [tab, setTab] = useState<"pending" | "stats">("pending");
  const [pending, setPending] = useState<ApprovalItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [analyticsDays, setAnalyticsDays] = useState(7);
  const [acting, setActing] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [showDetail, setShowDetail] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<"total" | "approval_rate" | "avg_response_seconds">("total");

  const fetchPending = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/hitl/admin/pending`, { credentials: "include" });
      if (res.ok) setPending((await res.json()).items || []);
    } catch { /* ignore */ }
  }, []);

  const fetchAnalytics = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/hitl/admin/analytics?days=${analyticsDays}`, { credentials: "include" });
      if (res.ok) setAnalytics(await res.json());
    } catch { /* ignore */ }
  }, [analyticsDays]);

  useEffect(() => {
    setLoading(true);
    Promise.all([fetchPending(), fetchAnalytics()]).finally(() => setLoading(false));
  }, [fetchPending, fetchAnalytics]);

  // 待审批页自动刷新
  useEffect(() => {
    if (tab !== "pending") return;
    const timer = setInterval(fetchPending, 15000);
    return () => clearInterval(timer);
  }, [tab, fetchPending]);

  async function handleAction(requestId: string, action: "approve" | "reject" | "cancel") {
    setActing(requestId);
    setError(""); setSuccessMsg("");
    try {
      const res = await fetch(`${API_BASE}/api/hitl/admin/force-action`, {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "include",
        body: JSON.stringify({ request_id: requestId, action, reason: `管理员${action === "approve" ? "强制批准" : action === "reject" ? "强制驳回" : "取消"}` }),
      });
      if (!res.ok) throw new Error(await res.text());
      const result = await res.json();
      setSuccessMsg(`✅ ${result.tool_name} 已${action === "approve" ? "批准" : action === "reject" ? "驳回" : "取消"}`);
      fetchPending();
    } catch (e: any) {
      setError("操作失败: " + e.message);
    } finally { setActing(null); }
  }

  async function handleCleanup() {
    setError(""); setSuccessMsg("");
    try {
      const res = await fetch(`${API_BASE}/api/hitl/admin/cleanup`, { method: "POST", credentials: "include" });
      const data = await res.json();
      setSuccessMsg(`已清理 ${data.expired_count} 个超时审批`);
      fetchPending();
    } catch (e: any) { setError("清理失败: " + e.message); }
  }

  if (loading && pending.length === 0 && !analytics) {
    return <div className="mx-auto flex max-w-5xl items-center justify-center px-4 py-20"><p className="text-gray-400">加载中...</p></div>;
  }

  const sortedTools = [...(analytics?.by_tool || [])].sort((a, b) => {
    if (sortBy === "approval_rate") return b.approval_rate - a.approval_rate;
    if (sortBy === "avg_response_seconds") return (a.avg_response_seconds || 9999) - (b.avg_response_seconds || 9999);
    return b.total - a.total;
  });

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">审批管理</h1>
          <p className="mt-1 text-sm text-gray-500">管理 Agent 操作的人工审批请求</p>
        </div>
        <div className="flex items-center gap-3">
          {tab === "pending" && (
            <>
              <button onClick={handleCleanup} className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-50">清理超时</button>
              <button onClick={fetchPending} className="rounded-md bg-blue-600 px-3 py-1.5 text-sm text-white hover:bg-blue-700">刷新</button>
            </>
          )}
          {tab === "stats" && (
            <select value={analyticsDays} onChange={e => setAnalyticsDays(Number(e.target.value))}
              className="rounded-md border border-gray-300 px-3 py-1.5 text-sm">
              <option value={1}>近 1 天</option>
              <option value={7}>近 7 天</option>
              <option value={30}>近 30 天</option>
              <option value={90}>近 90 天</option>
            </select>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="mb-6 border-b border-gray-200">
        <div className="flex gap-6">
          <button onClick={() => setTab("pending")}
            className={`pb-2 text-sm font-medium border-b-2 transition-colors ${tab === "pending" ? "border-blue-600 text-blue-600" : "border-transparent text-gray-500 hover:text-gray-700"}`}>
            待审批 {pending.length > 0 && <span className="ml-1 rounded-full bg-red-100 px-1.5 py-0.5 text-xs text-red-600">{pending.length}</span>}
          </button>
          <button onClick={() => setTab("stats")}
            className={`pb-2 text-sm font-medium border-b-2 transition-colors ${tab === "stats" ? "border-blue-600 text-blue-600" : "border-transparent text-gray-500 hover:text-gray-700"}`}>
            统计面板
          </button>
        </div>
      </div>

      {/* Messages */}
      {error && <div className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {successMsg && <div className="mb-4 rounded-md bg-green-50 p-3 text-sm text-green-700">{successMsg}</div>}

      {/* ══════════════════════════════════ Tab: 待审批 ══════════════════════════════════ */}
      {tab === "pending" && (
        pending.length === 0 ? (
          <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
            <p className="text-4xl">✅</p>
            <p className="mt-2 text-gray-500">没有待审批的请求</p>
          </div>
        ) : (
          <div className="space-y-3">
            {pending.map((item) => (
              <div key={item.request_id} className="rounded-lg border border-gray-200 bg-white p-4">
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <h3 className="font-medium text-gray-900">{item.display_name}</h3>
                      <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${MUTATION_COLORS[item.mutation_type] || "bg-gray-100 text-gray-800"}`}>
                        {MUTATION_LABELS[item.mutation_type] || item.mutation_type}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-3 text-xs text-gray-500">
                      <span>👤 {item.user_name || item.user_id}</span>
                      <span>🕐 {formatTime(item.created_at)}</span>
                      <span className="font-mono text-gray-400">{item.request_id}</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={() => handleAction(item.request_id, "approve")} disabled={acting === item.request_id}
                      className="rounded-md bg-green-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50">
                      {acting === item.request_id ? "..." : "批准"}
                    </button>
                    <button onClick={() => handleAction(item.request_id, "reject")} disabled={acting === item.request_id}
                      className="rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50">
                      驳回
                    </button>
                    <button onClick={() => setShowDetail(showDetail === item.request_id ? null : item.request_id)}
                      className="rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-600 hover:bg-gray-50">
                      {showDetail === item.request_id ? "收起" : "详情"}
                    </button>
                  </div>
                </div>
                {showDetail === item.request_id && (
                  <div className="mt-3 rounded-md border border-gray-100 bg-gray-50 p-3">
                    <pre className="whitespace-pre-wrap text-sm text-gray-700">{item.preview}</pre>
                    <div className="mt-2 text-xs text-gray-400">
                      <p>工具: {item.tool_name} | 用户: {item.user_id} | ID: {item.request_id}</p>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )
      )}

      {/* ══════════════════════════════════ Tab: 统计面板 ══════════════════════════════════ */}
      {tab === "stats" && analytics && (
        <div className="space-y-6">

          {/* ── 总览卡片 ── */}
          <div className="grid grid-cols-3 gap-4 sm:grid-cols-5">
            {[
              { label: "总请求", value: analytics.overview.total, color: "text-gray-900" },
              { label: "已批准", value: analytics.overview.approved, color: "text-green-600" },
              { label: "已驳回", value: analytics.overview.rejected, color: "text-red-500" },
              { label: "已超时", value: analytics.overview.expired, color: "text-yellow-500" },
              { label: "待处理", value: analytics.overview.pending, color: "text-blue-500" },
            ].map((card, i) => (
              <div key={i} className="rounded-lg border border-gray-200 bg-white p-4">
                <p className="text-sm text-gray-500">{card.label}</p>
                <p className={`mt-1 text-2xl font-bold ${card.color}`}>{card.value}</p>
              </div>
            ))}
          </div>

          {/* ── 关键指标 ── */}
          <div className="grid grid-cols-3 gap-4">
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <p className="text-sm text-gray-500">📊 批准率</p>
              <p className="mt-1 text-2xl font-bold text-gray-900">{pct(analytics.overview.approval_rate)}</p>
              <div className="mt-2">
                <ProgressBar approved={analytics.overview.approved} rejected={analytics.overview.rejected} expired={analytics.overview.expired} total={analytics.overview.total} />
              </div>
            </div>
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <p className="text-sm text-gray-500">⏱ 平均响应时间</p>
              <p className="mt-1 text-2xl font-bold text-gray-900">{fmtSeconds(analytics.overview.avg_response_seconds)}</p>
              <p className="mt-1 text-xs text-gray-400">从创建到审批完成</p>
            </div>
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <p className="text-sm text-gray-500">⚙️ 操作执行成功率</p>
              <p className="mt-1 text-2xl font-bold text-gray-900">{pct(analytics.execution_success_rate)}</p>
              <p className="mt-1 text-xs text-gray-400">批准后实际执行的成功率</p>
            </div>
          </div>

          {/* ── 近 7 天趋势 ── */}
          <div className="rounded-lg border border-gray-200 bg-white p-4">
            <h3 className="mb-3 text-sm font-medium text-gray-700">📈 近 7 天趋势</h3>
            {analytics.trend.length > 0 ? (
              <div>
                <TrendChart data={analytics.trend} />
                <div className="mt-3 grid grid-cols-7 gap-1 text-center text-xs text-gray-500">
                  {analytics.trend.map((d, i) => (
                    <div key={i} className="rounded bg-gray-50 p-1">
                      <div className="font-medium text-gray-700">{d.total}</div>
                      <div className="text-green-600">{d.approved}</div>
                      <div className="text-red-400">{d.rejected}</div>
                      {d.expired > 0 && <div className="text-yellow-500">{d.expired}</div>}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="py-4 text-center text-sm text-gray-400">暂无趋势数据</p>
            )}
          </div>

          {/* ── 操作类型排行 ── */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-medium text-gray-700">🔧 操作类型排行</h3>
                <select value={sortBy} onChange={e => setSortBy(e.target.value as any)}
                  className="rounded border border-gray-200 px-2 py-0.5 text-xs text-gray-500">
                  <option value="total">按请求数</option>
                  <option value="approval_rate">按批准率</option>
                  <option value="avg_response_seconds">按响应时间</option>
                </select>
              </div>
              {sortedTools.length > 0 ? (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-gray-400">
                      <th className="pb-1 font-normal">操作</th>
                      <th className="pb-1 font-normal">总数</th>
                      <th className="pb-1 font-normal">批准</th>
                      <th className="pb-1 font-normal">驳回</th>
                      <th className="pb-1 font-normal">批准率</th>
                      <th className="pb-1 font-normal">响应时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedTools.map((t, i) => (
                      <tr key={i} className="border-t border-gray-50">
                        <td className="py-1.5 text-gray-900">{t.display_name}</td>
                        <td className="py-1.5">{t.total}</td>
                        <td className="py-1.5 text-green-600">{t.approved}</td>
                        <td className="py-1.5 text-red-400">{t.rejected}</td>
                        <td className="py-1.5 font-medium">{pct(t.approval_rate)}</td>
                        <td className="py-1.5 text-gray-500">{fmtSeconds(t.avg_response_seconds)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="py-4 text-center text-sm text-gray-400">暂无数据</p>
              )}
            </div>

            {/* ── 用户排行 ── */}
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <h3 className="mb-3 text-sm font-medium text-gray-700">👤 用户排行</h3>
              {analytics.by_user.length > 0 ? (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-gray-400">
                      <th className="pb-1 font-normal">用户</th>
                      <th className="pb-1 font-normal">请求数</th>
                      <th className="pb-1 font-normal">批准率</th>
                      <th className="pb-1 font-normal">平均响应</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.by_user.map((u, i) => (
                      <tr key={i} className="border-t border-gray-50">
                        <td className="py-1.5 text-gray-900">{u.user_name}</td>
                        <td className="py-1.5">{u.total}</td>
                        <td className="py-1.5 font-medium">{pct(u.approval_rate)}</td>
                        <td className="py-1.5 text-gray-500">{fmtSeconds(u.avg_response_seconds)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="py-4 text-center text-sm text-gray-400">暂无数据</p>
              )}
            </div>
          </div>

          {/* ── 响应时间分布 + 小时热度 ── */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <h3 className="mb-3 text-sm font-medium text-gray-700">⏱ 响应时间分布</h3>
              {analytics.response_distribution.length > 0 ? (
                <BarChart data={analytics.response_distribution} labelKey="bucket" valueKey="count" color="bg-blue-500" />
              ) : (
                <p className="py-4 text-center text-sm text-gray-400">暂无数据</p>
              )}
            </div>
            <div className="rounded-lg border border-gray-200 bg-white p-4">
              <h3 className="mb-3 text-sm font-medium text-gray-700">🕐 提交时间分布（近 7 天）</h3>
              <HourlyChart data={analytics.hourly} />
              <div className="mt-1 text-center text-xs text-gray-400">0  ──────────────────────────── 24</div>
            </div>
          </div>

        </div>
      )}
    </div>
  );
}
