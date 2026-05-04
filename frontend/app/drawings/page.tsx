"use client";
import { useEffect, useState, useCallback } from "react";
import {
  listDrawings,
  uploadDrawing,
  uploadBom,
  scanDrawings,
  deleteDrawing,
  getBomTree,
  listDrawingFolders,
  createDrawingFolder,
  Drawing,
  BOMItem,
} from "@/lib/drawing-api";

const STATUS_BADGE: Record<string, string> = {
  parsed: "bg-green-100 text-green-800",
  parsing: "bg-yellow-100 text-yellow-800",
  no_file: "bg-orange-100 text-orange-800",
  failed: "bg-red-100 text-red-800",
};

function BomTreeView({ bomTree }: { bomTree: BOMItem[] }) {
  if (!bomTree.length) return <p className="text-sm text-gray-400">无 BOM 数据</p>;

  const renderItem = (item: BOMItem, indent: number) => (
    <div key={item.id}>
      <div
        className="flex items-center gap-4 py-1.5 text-sm"
        style={{ paddingLeft: `${indent * 20}px` }}
      >
        <span className="w-8 text-gray-400">{item.item_no}</span>
        <span className="w-28 font-mono text-gray-800">{item.part_number}</span>
        <span className="w-40 text-gray-700">{item.part_name}</span>
        <span className="w-10 text-center text-gray-600">{item.quantity}</span>
        <span className="w-24 text-gray-500">{item.material}</span>
        <span className="text-gray-400">{item.remark}</span>
        {item.has_child_drawing && (
          <span className="text-xs text-blue-500">(有零件图)</span>
        )}
        {!item.child_drawing_id && (
          <span className="text-xs text-orange-500">(缺图纸)</span>
        )}
      </div>
      {item.children?.map((child) => renderItem(child, indent + 1))}
    </div>
  );

  return (
    <div className="rounded-lg border bg-white p-4">
      <div className="flex items-center gap-4 border-b pb-2 text-xs font-medium text-gray-500">
        <span className="w-8">序号</span>
        <span className="w-28">图号</span>
        <span className="w-40">名称</span>
        <span className="w-10 text-center">数量</span>
        <span className="w-24">材料</span>
        <span>备注</span>
      </div>
      {bomTree.map((item) => renderItem(item, 0))}
    </div>
  );
}

export default function DrawingsPage() {
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [uploading, setUploading] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [bomTree, setBomTree] = useState<BOMItem[]>([]);
  const [loadingBom, setLoadingBom] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);
  const [error, setError] = useState<string>("");
  const [folders, setFolders] = useState<string[]>([]);
  const [browseFolder, setBrowseFolder] = useState("");
  const [uploadFolder, setUploadFolder] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [showNewFolder, setShowNewFolder] = useState(false);
  const [showFolderPicker, setShowFolderPicker] = useState(false);

  const fetchDrawings = useCallback(async (folder = "") => {
    try {
      setDrawings(await listDrawings(folder));
    } catch (err) {
      setError(err instanceof Error ? err.message : "获取图纸列表失败");
    }
  }, []);

  useEffect(() => {
    fetchDrawings(browseFolder);
    listDrawingFolders().then(setFolders).catch(() => {});
  }, [fetchDrawings, browseFolder]);

  const handlePdfUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await uploadDrawing(file, uploadFolder);
      await fetchDrawings(browseFolder);
      listDrawingFolders().then(setFolders).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "上传失败");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleBomUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const result = await uploadBom(file);
      setUploadResult(
        `BOM 导入完成: ${result.total_items} 项, ${result.matched} 项已匹配图纸, ${result.unmatched} 项未匹配`
      );
      await fetchDrawings(browseFolder);
    } catch (err) {
      setError(err instanceof Error ? err.message : "BOM 导入失败");
    } finally {
      e.target.value = "";
    }
  };

  const handleScan = async () => {
    try {
      const result = await scanDrawings();
      setUploadResult(result.message);
      await fetchDrawings(browseFolder);
    } catch (err) {
      setError(err instanceof Error ? err.message : "扫描失败");
    }
  };

  const handleSelect = async (id: string) => {
    setSelectedId(id);
    setLoadingBom(true);
    try {
      const tree = await getBomTree(id);
      setBomTree(tree);
    } catch (err) {
      setError(err instanceof Error ? err.message : "获取 BOM 失败");
      setBomTree([]);
    } finally {
      setLoadingBom(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("确定删除此图纸?")) return;
    try {
      await deleteDrawing(id);
      if (selectedId === id) {
        setSelectedId(null);
        setBomTree([]);
      }
      await fetchDrawings(browseFolder);
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">图纸管理</h1>
        <p className="mt-1 text-sm text-gray-500">
          上传工程图纸 (PDF) 或导入 Excel BOM 表，自动解析标题栏和明细栏
        </p>
      </div>

      <div className="mb-8 grid grid-cols-2 gap-4">
        <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <label className="cursor-pointer">
            <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
              {uploading ? "解析中..." : "上传图纸 PDF"}
            </span>
            <input
              type="file"
              accept=".pdf"
              onChange={handlePdfUpload}
              disabled={uploading}
              className="hidden"
            />
            <p className="mt-1 text-xs text-gray-500">自动解析标题栏 + 明细栏</p>
          </label>
          <div className="mt-3 flex items-center justify-center gap-2">
            <div className="relative">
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
                        onKeyDown={async (e) => {
                          if (e.key === "Enter") {
                            const name = newFolderName.trim();
                            if (!name) return;
                            await createDrawingFolder(name);
                            setFolders(await listDrawingFolders());
                            setUploadFolder(name);
                            setNewFolderName("");
                            setShowNewFolder(false);
                          }
                        }}
                      />
                      <button
                        onClick={async () => {
                          const name = newFolderName.trim();
                          if (!name) return;
                          await createDrawingFolder(name);
                          setFolders(await listDrawingFolders());
                          setUploadFolder(name);
                          setNewFolderName("");
                          setShowNewFolder(false);
                        }}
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
          </div>
        </div>
        <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <label className="cursor-pointer">
            <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
              导入 Excel BOM
            </span>
            <input
              type="file"
              accept=".xlsx,.xls,.csv"
              onChange={handleBomUpload}
              className="hidden"
            />
            <p className="mt-1 text-xs text-gray-500">按图号自动匹配已有图纸</p>
          </label>
        </div>
      </div>

      {uploadResult && (
        <div className="mb-4 rounded-md bg-blue-50 p-3 text-sm text-blue-700">
          {uploadResult}
          <button onClick={() => setUploadResult(null)} className="ml-2 font-bold">
            x
          </button>
        </div>
      )}

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      <div className="mb-4">
        <button
          onClick={handleScan}
          className="rounded-md bg-gray-100 px-4 py-1.5 text-sm text-gray-600 hover:bg-gray-200"
        >
          扫描目录批量导入
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-gray-800">图纸列表</h2>
          </div>
          <div className="mb-3 flex flex-wrap gap-1.5">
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
          <div className="space-y-2">
            {drawings.length === 0 && (
              <p className="text-sm text-gray-400">暂无图纸</p>
            )}
            {drawings.map((d) => (
              <div
                key={d.id}
                className={`flex cursor-pointer items-center justify-between rounded-lg border bg-white px-4 py-3 transition ${
                  selectedId === d.id ? "border-blue-400 ring-1 ring-blue-200" : ""
                }`}
                onClick={() => handleSelect(d.id)}
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-gray-900">
                    {d.drawing_number || d.filename}
                  </p>
                  <p className="truncate text-xs text-gray-500">
                    {d.drawing_name || "未解析"}
                  </p>
                  {d.material_code && (
                    <p className="truncate text-xs font-mono text-purple-600">
                      物料编码: {d.material_code}
                    </p>
                  )}
                  <p className="text-xs text-gray-400">
                    {d.filename} · {d.page_count}页
                    {d.folder_path && <> · 📁 {d.folder_path}</>}
                  </p>
                </div>
                <div className="ml-3 flex items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      STATUS_BADGE[d.status] || "bg-gray-100 text-gray-800"
                    }`}
                  >
                    {d.status === "parsed"
                      ? "已解析"
                      : d.status === "parsing"
                      ? "解析中"
                      : d.status === "no_file"
                      ? "缺文件"
                      : d.status === "failed"
                      ? "失败"
                      : d.status}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(d.id);
                    }}
                    className="text-xs text-red-400 hover:text-red-600"
                  >
                    删除
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div>
          <h2 className="mb-3 text-lg font-semibold text-gray-800">
            {selectedId ? "BOM 明细" : "选择图纸查看 BOM"}
          </h2>
          {loadingBom ? (
            <p className="text-sm text-gray-400">加载中...</p>
          ) : selectedId ? (
            <BomTreeView bomTree={bomTree} />
          ) : (
            <p className="text-sm text-gray-400">请在左侧选择一张图纸</p>
          )}
        </div>
      </div>
    </div>
  );
}
