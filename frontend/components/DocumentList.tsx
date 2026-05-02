"use client";
import { useState, useEffect } from "react";
import { listDocuments, uploadDocument, deleteDocument, reprocessDocument, type Document } from "@/lib/api";

const STATUS_LABEL: Record<string, string> = {
  ready: "已就绪",
  processing: "处理中",
  pending: "等待中",
  failed: "失败",
};

const STATUS_BADGE: Record<string, string> = {
  ready: "bg-green-100 text-green-800",
  processing: "bg-yellow-100 text-yellow-800",
  pending: "bg-gray-100 text-gray-500",
  failed: "bg-red-100 text-red-800",
};

export default function DocumentList() {
  const [docs, setDocs] = useState<Document[]>([]);
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [reprocessing, setReprocessing] = useState<string | null>(null);
  const [error, setError] = useState<string>("");

  const fetchDocs = async () => {
    try {
      const data = await listDocuments();
      setDocs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "获取文档列表失败");
    }
  };

  useEffect(() => {
    fetchDocs();
    const interval = setInterval(fetchDocs, 3000);
    return () => clearInterval(interval);
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await uploadDocument(file);
      await fetchDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "上传失败");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`确定删除"${filename}"？此操作不可撤销。`)) return;
    setDeleting(id);
    try {
      await deleteDocument(id);
      await fetchDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    } finally {
      setDeleting(null);
    }
  };

  const handleReprocess = async (id: string, filename: string) => {
    if (!confirm(`重新处理"${filename}"？`)) return;
    setReprocessing(id);
    try {
      await reprocessDocument(id);
      await fetchDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "重新处理失败");
    } finally {
      setReprocessing(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
        <label className="cursor-pointer">
          <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
            {uploading ? "上传中..." : "上传文档"}
          </span>
          <input
            type="file"
            accept=".pdf,.docx,.md,.txt,.html"
            onChange={handleUpload}
            disabled={uploading}
            className="hidden"
          />
          <p className="mt-1 text-xs text-gray-500">PDF, DOCX, Markdown, TXT, HTML</p>
        </label>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      <div className="space-y-2">
        {docs.length === 0 && (
          <p className="text-sm text-gray-400">暂无文档</p>
        )}
        {docs.map((doc) => (
          <div key={doc.id} className="flex items-center justify-between rounded-lg border bg-white px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-gray-900">{doc.filename}</p>
              <p className="text-xs text-gray-500">{new Date(doc.created_at).toLocaleString()}</p>
            </div>
            <div className="ml-3 flex items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                  STATUS_BADGE[doc.status] || "bg-gray-100 text-gray-800"
                }`}
              >
                {STATUS_LABEL[doc.status] || doc.status}
              </span>

              {(doc.status === "ready" || doc.status === "failed") && (
                <button
                  onClick={() => handleReprocess(doc.id, doc.filename)}
                  disabled={reprocessing === doc.id}
                  className="text-xs text-blue-500 hover:text-blue-700 disabled:opacity-50"
                >
                  {reprocessing === doc.id ? "..." : "重新处理"}
                </button>
              )}

              <button
                onClick={() => handleDelete(doc.id, doc.filename)}
                disabled={deleting === doc.id}
                className="text-xs text-red-400 hover:text-red-600 disabled:opacity-50"
              >
                {deleting === doc.id ? "..." : "删除"}
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
