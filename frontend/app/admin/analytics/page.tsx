"use client";
import { useEffect, useState } from "react";
import { AnalyticsSummary, FeedbackTrend, getAnalyticsSummary, getFeedbackTrend } from "@/lib/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export default function AnalyticsPage() {
  const [user, setUser] = useState<{ role?: string } | null>();
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [trend, setTrend] = useState<FeedbackTrend[]>([]);
  const [days, setDays] = useState(7);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API_BASE}/api/auth/me`, { credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((u) => setUser(u))
      .catch(() => setUser(null));
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([getAnalyticsSummary(days), getFeedbackTrend(14)])
      .then(([s, t]) => {
        setSummary(s);
        setTrend(t);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [days]);

  if (!user) {
    return (
      <div className="mx-auto flex max-w-3xl items-center justify-center px-4 py-20">
        <p className="text-gray-400">请先登录</p>
      </div>
    );
  }
  if (user.role !== "admin") {
    return (
      <div className="mx-auto flex max-w-3xl items-center justify-center px-4 py-20">
        <p className="text-gray-400">仅管理员可见</p>
      </div>
    );
  }

  if (loading || !summary) {
    return (
      <div className="mx-auto flex max-w-5xl items-center justify-center px-4 py-20">
        <p className="text-gray-400">加载中...</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-8 flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">数据分析看板</h1>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-lg border border-gray-300 px-3 py-2 text-sm"
        >
          <option value={7}>最近 7 天</option>
          <option value={30}>最近 30 天</option>
          <option value={90}>最近 90 天</option>
        </select>
      </div>

      {/* ── 概览卡片 ── */}
      <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4">
        <SummaryCard label={`近${days}天会话`} value={summary.recent_conversations} />
        <SummaryCard label={`近${days}天消息`} value={summary.recent_messages} />
        <SummaryCard
          label={`近${days}天反馈`}
          value={summary.recent_helpful + summary.recent_not_helpful}
          sub={`满意率 ${summary.recent_helpful_rate}%`}
        />
        <SummaryCard
          label="日活跃会话"
          value={summary.daily_active_conversations}
        />
      </div>

      <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4">
        <SummaryCard label="全部会话" value={summary.total_conversations} />
        <SummaryCard label="全部消息" value={summary.total_messages} />
        <SummaryCard label="全部反馈" value={summary.total_feedback} sub={`好评 ${summary.helpful} / 差评 ${summary.not_helpful}`} />
        <SummaryCard label="总好评率" value={`${summary.helpful_rate}%`} />
      </div>

      {/* ── 反馈趋势 ── */}
      <section className="mb-8 rounded-xl border bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">反馈趋势（近14天）</h2>
        {trend.length === 0 ? (
          <p className="text-sm text-gray-400">暂无反馈数据</p>
        ) : (
          <div className="space-y-2">
            {trend.map((d) => (
              <div key={d.date} className="flex items-center gap-3 text-sm">
                <span className="w-24 shrink-0 text-gray-500">{d.date}</span>
                <div className="flex h-6 flex-1 overflow-hidden rounded-full bg-gray-100">
                  <div
                    className="bg-green-500 transition-all"
                    style={{
                      width: d.total > 0
                        ? `${(d.helpful / d.total) * 100}%`
                        : "0%",
                    }}
                  />
                  <div
                    className="bg-red-400 transition-all"
                    style={{
                      width: d.total > 0
                        ? `${(d.not_helpful / d.total) * 100}%`
                        : "0%",
                    }}
                  />
                </div>
                <span className="w-20 shrink-0 text-right text-gray-400">
                  {d.helpful}/{d.not_helpful}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ── 热门搜索 ── */}
      <section className="mb-8 rounded-xl border bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">
          近{days}天热门搜索
        </h2>
        {summary.top_queries.length === 0 ? (
          <p className="text-sm text-gray-400">暂无搜索数据</p>
        ) : (
          <div className="space-y-2">
            {summary.top_queries.map((q, i) => (
              <div key={i} className="flex items-center gap-3 text-sm">
                <span className="w-6 shrink-0 text-gray-400">#{i + 1}</span>
                <span className="flex-1 truncate text-gray-800">{q.query}</span>
                <span className="shrink-0 rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-600">
                  {q.count} 次
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string | number;
  sub?: string;
}) {
  return (
    <div className="rounded-xl border bg-white p-4">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="mt-1 text-2xl font-bold text-gray-900">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-gray-400">{sub}</p>}
    </div>
  );
}
