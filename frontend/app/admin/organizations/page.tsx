"use client";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/context/AuthContext";
import {
  getOrgTree, createOrganization, deleteOrganization,
  listOrganizations, bindOrgGroup, unbindOrgGroup,
  type OrgNode, type Organization,
} from "@/lib/org-api";
import { listGroups, type Group } from "@/lib/group-api";

function OrgTreeView({ nodes, level = 0 }: { nodes: OrgNode[]; level?: number }) {
  return (
    <ul className={`space-y-1 ${level > 0 ? "ml-6 border-l border-gray-200 pl-4" : ""}`}>
      {nodes.map((node) => (
        <li key={node.id}>
          <div className="flex items-center gap-2 py-1">
            <span className="text-sm">{node.name}</span>
            {node.description && (
              <span className="text-xs text-gray-400">— {node.description}</span>
            )}
          </div>
          {node.children.length > 0 && (
            <OrgTreeView nodes={node.children} level={level + 1} />
          )}
        </li>
      ))}
    </ul>
  );
}

export default function AdminOrganizationsPage() {
  const { user } = useAuth();
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [tree, setTree] = useState<OrgNode[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newParentId, setNewParentId] = useState("");

  // Policy binding
  const [expandedOrg, setExpandedOrg] = useState<string | null>(null);
  const [boundGroups, setBoundGroups] = useState<{ [orgId: string]: { id: string; name: string }[] }>({});

  const fetchData = async () => {
    try {
      const [o, t, g] = await Promise.all([
        listOrganizations(),
        getOrgTree(),
        listGroups(),
      ]);
      setOrgs(o);
      setTree(t);
      setGroups(g);
    } catch {
      setError("无法加载数据");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user?.role === "admin") fetchData();
    else setLoading(false);
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await createOrganization({
        name: newName,
        description: newDesc,
        parent_id: newParentId || undefined,
      });
      setNewName("");
      setNewDesc("");
      setNewParentId("");
      setShowCreate(false);
      await fetchData();
    } catch (err: any) {
      setError(err.message || "创建失败");
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`确定删除组织"${name}"？子节点将自动解除挂载。`)) return;
    try {
      await deleteOrganization(id);
      await fetchData();
      if (expandedOrg === id) setExpandedOrg(null);
    } catch {
      setError("删除失败");
    }
  };

  const togglePolicy = async (orgId: string) => {
    if (expandedOrg === orgId) {
      setExpandedOrg(null);
      return;
    }
    try {
      setExpandedOrg(orgId);
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/organizations/${orgId}/groups`, {
        credentials: "include",
      });
      const data = await res.json();
      setBoundGroups((prev) => ({ ...prev, [orgId]: data }));
    } catch {
      setError("无法加载策略绑定");
    }
  };

  const handleBind = async (orgId: string, groupId: string) => {
    try {
      await bindOrgGroup(orgId, groupId);
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/organizations/${orgId}/groups`, {
        credentials: "include",
      });
      const data = await res.json();
      setBoundGroups((prev) => ({ ...prev, [orgId]: data }));
    } catch {
      setError("绑定失败");
    }
  };

  const handleUnbind = async (orgId: string, groupId: string) => {
    try {
      await unbindOrgGroup(orgId, groupId);
      setBoundGroups((prev) => ({
        ...prev,
        [orgId]: (prev[orgId] || []).filter((g) => g.id !== groupId),
      }));
    } catch {
      setError("解绑失败");
    }
  };

  if (user?.role !== "admin") {
    return <p className="text-gray-500 text-center mt-10">仅管理员可访问</p>;
  }

  if (loading) return <p className="text-gray-400 text-center mt-10">加载中...</p>;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">组织架构管理</h1>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="bg-blue-600 text-white px-4 py-2 rounded text-sm hover:bg-blue-700"
        >
          创建组织节点
        </button>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-white p-4 rounded-lg shadow mb-6">
          <h2 className="font-semibold mb-3">创建新组织节点</h2>
          <div className="grid grid-cols-3 gap-3 mb-3">
            <input
              type="text"
              placeholder="名称"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
              required
            />
            <input
              type="text"
              placeholder="描述（可选）"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            />
            <select
              value={newParentId}
              onChange={(e) => setNewParentId(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            >
              <option value="">顶级节点（根节点）</option>
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="bg-green-600 text-white px-4 py-2 rounded text-sm hover:bg-green-700">
            创建
          </button>
        </form>
      )}

      {/* Tree View */}
      <div className="bg-white rounded-lg border p-4 mb-6">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">组织结构树</h2>
        {tree.length === 0 ? (
          <p className="text-sm text-gray-400">暂无组织节点</p>
        ) : (
          <OrgTreeView nodes={tree} />
        )}
      </div>

      {/* List View with Policy Binding */}
      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-gray-700">节点列表 & 策略绑定</h2>
        {orgs.map((o) => (
          <div key={o.id} className="bg-white rounded-lg border">
            <div className="flex items-center justify-between px-4 py-3">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-sm">{o.name}</span>
                  {o.parent_name && (
                    <span className="text-xs text-gray-400">
                      父节点: {o.parent_name}
                    </span>
                  )}
                </div>
                {o.description && (
                  <p className="text-xs text-gray-500 mt-0.5">{o.description}</p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => togglePolicy(o.id)}
                  className="text-xs text-blue-600 hover:text-blue-800"
                >
                  {expandedOrg === o.id ? "收起" : "策略绑定"}
                </button>
                <button
                  onClick={() => handleDelete(o.id, o.name)}
                  className="text-xs text-red-400 hover:text-red-600"
                >
                  删除
                </button>
              </div>
            </div>

            {expandedOrg === o.id && (
              <div className="border-t px-4 py-3 bg-gray-50">
                <h3 className="text-xs font-medium text-gray-600 mb-2">已绑定的用户组（策略）</h3>
                <div className="flex flex-wrap gap-2 mb-3">
                  {(boundGroups[o.id] || []).length === 0 && (
                    <p className="text-xs text-gray-400">暂无绑定</p>
                  )}
                  {(boundGroups[o.id] || []).map((g) => (
                    <span
                      key={g.id}
                      className="inline-flex items-center gap-1 bg-white border border-gray-200 rounded px-2 py-1 text-xs"
                    >
                      {g.name}
                      <button
                        onClick={() => handleUnbind(o.id, g.id)}
                        className="text-red-400 hover:text-red-600 ml-1"
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>

                <h3 className="text-xs font-medium text-gray-600 mb-2">绑定用户组</h3>
                <div className="flex flex-wrap gap-1">
                  {groups
                    .filter((g) => !(boundGroups[o.id] || []).find((bg) => bg.id === g.id))
                    .map((g) => (
                      <button
                        key={g.id}
                        onClick={() => handleBind(o.id, g.id)}
                        className="text-xs border border-gray-200 bg-white rounded px-2 py-1 hover:bg-blue-50 hover:border-blue-300"
                      >
                        {g.name}
                      </button>
                    ))}
                  {groups.filter((g) => !(boundGroups[o.id] || []).find((bg) => bg.id === g.id)).length === 0 && (
                    <p className="text-xs text-gray-400">所有用户组已绑定</p>
                  )}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
