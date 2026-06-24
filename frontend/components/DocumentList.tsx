"use client";
import { useState, useEffect, useRef } from "react";
import { listDocuments, uploadDocument, deleteDocument, reprocessDocument, listDocumentFolders, createDocumentFolder, type Document } from "@/lib/api";
import { listGroups, type Group } from "@/lib/group-api";
import { useAuth } from "@/lib/context/AuthContext";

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
  const { user } = useAuth();
  const [docs, setDocs] = useState<Document[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [reprocessing, setReprocessing] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [permission, setPermission] = useState("public");
  const [selectedGroups, setSelectedGroups] = useState<string[]>([]);
  const [showGroupPicker, setShowGroupPicker] = useState(false);
  const [folders, setFolders] = useState<string[]>([]);
  const [browseFolder, setBrowseFolder] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [uploadFolder, setUploadFolder] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [showNewFolder, setShowNewFolder] = useState(false);
  const [showFolderPicker, setShowFolderPicker] = useState(false);
  const folderRef = useRef<HTMLDivElement>(null);

  const fetchDocs = async (folder = "", search = "") => {
    try {
      const data = await listDocuments(folder, search);
      setDocs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "获取文档列表失败");
    }
  };

  const fetchGroups = async () => {
    try {
      const data = await listGroups();
      setGroups(data);
    } catch {
      // not critical
    }
  };

  useEffect(() => {
    fetchDocs(browseFolder, searchTerm);
    const interval = setInterval(() => fetchDocs(browseFolder, searchTerm), 3000);
    return () => clearInterval(interval);
  }, [browseFolder, searchTerm]);

  useEffect(() => {
    if (user?.role === "admin") fetchGroups();
  }, [user]);

  const fetchFolders = async () => {
    try {
      setFolders(await listDocumentFolders());
    } catch { /* not critical */ }
  };

  useEffect(() => {
    fetchFolders();
  }, []);

  const handleClickOutside = (e: MouseEvent) => {
    if (folderRef.current && !folderRef.current.contains(e.target as Node)) {
      setShowFolderPicker(false);
    }
  };

  useEffect(() => {
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const groupIds = permission === "group" ? selectedGroups.join(",") : "";
      await uploadDocument(file, permission, groupIds, uploadFolder);
      await fetchDocs(browseFolder);
      await fetchFolders();
      setPermission("public");
      setSelectedGroups([]);
      setUploadFolder("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "上传失败");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleCreateFolder = async () => {
    const name = newFolderName.trim();
    if (!name) return;
    try {
      await createDocumentFolder(name);
      setFolders(await listDocumentFolders());
      setUploadFolder(name);
      setNewFolderName("");
      setShowNewFolder(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建文件夹失败");
    }
  };

  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`确定删除"${filename}"？此操作不可撤销。`)) return;
    setDeleting(id);
    try {
      await deleteDocument(id);
      await fetchDocs(browseFolder);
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
      await fetchDocs(browseFolder);
    } catch (err) {
      setError(err instanceof Error ? err.message : "重新处理失败");
    } finally {
      setReprocessing(null);
    }
  };

  const toggleGroup = (gid: string) => {
    setSelectedGroups((prev) =>
      prev.includes(gid) ? prev.filter((id) => id !== gid) : [...prev, gid]
    );
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-dashed border-gray-300 p-6">
        <div className="text-center">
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
          </label>
          <p className="mt-1 text-xs text-gray-500">PDF, DOCX, Markdown, TXT, HTML</p>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <div className="relative" ref={folderRef}>
            <button
              type="button"
              onClick={() => setShowFolderPicker(!showFolderPicker)}
              className="text-xs border border-gray-300 rounded px-2 py-1 hover:bg-gray-50"
            >
              {uploadFolder ? `文件夹: ${uploadFolder}` : "选择文件夹"}
            </button>
            {showFolderPicker && (
              <div className="absolute top-7 left-0 z-10 bg-white border border-gray-200 rounded shadow-lg p-2 min-w-[180px]">
                <button
                  className="w-full text-left px-2 py-1 text-xs hover:bg-gray-50 rounded"
                  onClick={() => { setUploadFolder(""); setShowFolderPicker(false); }}
                >
                  根目录
                </button>
                {folders.map((f) => (
                  <button
                    key={f}
                    className="w-full text-left px-2 py-1 text-xs hover:bg-gray-50 rounded"
                    onClick={() => { setUploadFolder(f); setShowFolderPicker(false); }}
                  >
                    📁 {f}
                  </button>
                ))}
                {showNewFolder ? (
                  <div className="flex gap-1 px-2 py-1">
                    <input
                      value={newFolderName}
                      onChange={(e) => setNewFolderName(e.target.value)}
                      placeholder="文件夹名称"
                      className="w-full border border-gray-300 rounded px-1.5 py-0.5 text-xs"
                      onKeyDown={(e) => e.key === "Enter" && handleCreateFolder()}
                    />
                    <button
                      onClick={handleCreateFolder}
                      className="text-xs text-blue-600 hover:text-blue-800"
                    >
                      确定
                    </button>
                  </div>
                ) : (
                  <button
                    className="w-full text-left px-2 py-1 text-xs text-blue-600 hover:bg-blue-50 rounded"
                    onClick={() => setShowNewFolder(true)}
                  >
                    + 新建文件夹
                  </button>
                )}
              </div>
            )}
          </div>

          {user?.role === "admin" && (
            <>
            <div className="flex items-center gap-2">
              <label className="text-xs text-gray-500">权限：</label>
              <select
                value={permission}
                onChange={(e) => { setPermission(e.target.value); setShowGroupPicker(false); }}
                className="border border-gray-300 rounded px-2 py-1 text-xs"
              >
                <option value="public">公开</option>
                <option value="group">指定用户组</option>
              </select>
            </div>

            {permission === "group" && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setShowGroupPicker(!showGroupPicker)}
                  className="text-xs border border-gray-300 rounded px-2 py-1 hover:bg-gray-50"
                >
                  {selectedGroups.length > 0
                    ? `已选 ${selectedGroups.length} 个用户组`
                    : "选择用户组"}
                </button>
                {showGroupPicker && (
                  <div className="absolute top-7 left-0 z-10 bg-white border border-gray-200 rounded shadow-lg p-2 min-w-[180px]">
                    {groups.length === 0 && (
                      <p className="text-xs text-gray-400 p-2">暂无用户组</p>
                    )}
                    {groups.map((g) => (
                      <label
                        key={g.id}
                        className="flex items-center gap-2 px-2 py-1 hover:bg-gray-50 rounded cursor-pointer text-xs"
                      >
                        <input
                          type="checkbox"
                          checked={selectedGroups.includes(g.id)}
                          onChange={() => toggleGroup(g.id)}
                        />
                        {g.name}
                      </label>
                    ))}
                  </div>
                )}
              </div>
            )}
            </>
          )}
        </div>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      <div className="mb-4 flex flex-wrap gap-1.5">
        <button
          onClick={() => setBrowseFolder("")}
          className={`rounded-full px-3 py-1 text-xs font-medium transition ${
            !browseFolder
              ? "bg-blue-600 text-white"
              : "bg-gray-100 text-gray-600 hover:bg-gray-200"
          }`}
        >
          全部
        </button>
        {folders.map((f) => (
          <button
            key={f}
            onClick={() => setBrowseFolder(f)}
            className={`rounded-full px-3 py-1 text-xs font-medium transition ${
              browseFolder === f
                ? "bg-blue-600 text-white"
                : "bg-gray-100 text-gray-600 hover:bg-gray-200"
            }`}
          >
            {f}
          </button>
        ))}
      </div>
      {/* 搜索框 — 模糊匹配文档文件名 */}
      <div className="mb-3">
        <input
          type="text"
          placeholder="🔍 搜索文档文件名..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
        />
      </div>

      <div className="space-y-2">
        {docs.length === 0 && (
          <p className="text-sm text-gray-400">暂无文档</p>
        )}
        {docs.map((doc) => (
          <div key={doc.id} className="flex items-center justify-between rounded-lg border bg-white px-4 py-3">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <p className="truncate text-sm font-medium text-gray-900">{doc.filename}</p>
                <span className={`text-xs px-1.5 py-0.5 rounded ${
                  doc.permission === "group"
                    ? "bg-orange-100 text-orange-700"
                    : "bg-green-100 text-green-700"
                }`}>
                  {doc.permission === "group" ? "指定用户组" : "公开"}
                </span>
              </div>
              <p className="text-xs text-gray-500">{new Date(doc.created_at).toLocaleString()}</p>
              {doc.folder_path && (
                <p className="text-xs text-gray-400">📁 {doc.folder_path}</p>
              )}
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
