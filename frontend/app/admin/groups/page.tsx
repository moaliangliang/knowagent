"use client";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/context/AuthContext";
import {
  listGroups, createGroup, deleteGroup,
  listGroupMembers, addGroupMember, removeGroupMember,
  type Group,
} from "@/lib/group-api";
import { adminListUsers, type User } from "@/lib/auth-api";

export default function AdminGroupsPage() {
  const { user } = useAuth();
  const [groups, setGroups] = useState<Group[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");

  // Member management
  const [expandedGroup, setExpandedGroup] = useState<string | null>(null);
  const [members, setMembers] = useState<{ [groupId: string]: { id: string; username: string; display_name: string }[] }>({});

  const fetchData = async () => {
    try {
      const [g, u] = await Promise.all([listGroups(), adminListUsers()]);
      setGroups(g);
      setUsers(u);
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
      await createGroup(newName, newDesc);
      setNewName("");
      setNewDesc("");
      setShowCreate(false);
      await fetchData();
    } catch (err: any) {
      setError(err.message || "创建失败");
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`确定删除用户组"${name}"？`)) return;
    try {
      await deleteGroup(id);
      await fetchData();
      if (expandedGroup === id) setExpandedGroup(null);
    } catch {
      setError("删除失败");
    }
  };

  const toggleMembers = async (groupId: string) => {
    if (expandedGroup === groupId) {
      setExpandedGroup(null);
      return;
    }
    try {
      setExpandedGroup(groupId);
      const m = await listGroupMembers(groupId);
      setMembers((prev) => ({ ...prev, [groupId]: m }));
    } catch {
      setError("无法加载成员");
    }
  };

  const handleAddMember = async (groupId: string, userId: string) => {
    try {
      await addGroupMember(groupId, userId);
      const m = await listGroupMembers(groupId);
      setMembers((prev) => ({ ...prev, [groupId]: m }));
    } catch {
      setError("添加成员失败");
    }
  };

  const handleRemoveMember = async (groupId: string, userId: string) => {
    try {
      await removeGroupMember(groupId, userId);
      const m = await listGroupMembers(groupId);
      setMembers((prev) => ({ ...prev, [groupId]: m }));
    } catch {
      setError("移除成员失败");
    }
  };

  if (user?.role !== "admin") {
    return <p className="text-gray-500 text-center mt-10">仅管理员可访问</p>;
  }

  if (loading) return <p className="text-gray-400 text-center mt-10">加载中...</p>;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">用户组管理</h1>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="bg-blue-600 text-white px-4 py-2 rounded text-sm hover:bg-blue-700"
        >
          创建用户组
        </button>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-white p-4 rounded-lg shadow mb-6">
          <h2 className="font-semibold mb-3">创建新用户组</h2>
          <div className="grid grid-cols-2 gap-3 mb-3">
            <input
              type="text"
              placeholder="组名称"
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
          </div>
          <button type="submit" className="bg-green-600 text-white px-4 py-2 rounded text-sm hover:bg-green-700">
            创建
          </button>
        </form>
      )}

      <div className="space-y-3">
        {groups.length === 0 && <p className="text-sm text-gray-400">暂无用户组</p>}
        {groups.map((g) => (
          <div key={g.id} className="bg-white rounded-lg border">
            <div className="flex items-center justify-between px-4 py-3">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-sm">{g.name}</span>
                  <span className="text-xs text-gray-400">
                    {g.member_count} 名成员
                  </span>
                </div>
                {g.description && (
                  <p className="text-xs text-gray-500 mt-0.5">{g.description}</p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => toggleMembers(g.id)}
                  className="text-xs text-blue-600 hover:text-blue-800"
                >
                  {expandedGroup === g.id ? "收起" : "管理成员"}
                </button>
                <button
                  onClick={() => handleDelete(g.id, g.name)}
                  className="text-xs text-red-400 hover:text-red-600"
                >
                  删除
                </button>
              </div>
            </div>

            {expandedGroup === g.id && (
              <div className="border-t px-4 py-3 bg-gray-50">
                <div className="mb-3">
                  <h3 className="text-xs font-medium text-gray-600 mb-2">当前成员</h3>
                  {(!members[g.id] || members[g.id].length === 0) && (
                    <p className="text-xs text-gray-400">暂无成员</p>
                  )}
                  <div className="flex flex-wrap gap-2">
                    {(members[g.id] || []).map((m) => (
                      <span
                        key={m.id}
                        className="inline-flex items-center gap-1 bg-white border border-gray-200 rounded px-2 py-1 text-xs"
                      >
                        {m.display_name || m.username}
                        <button
                          onClick={() => handleRemoveMember(g.id, m.id)}
                          className="text-red-400 hover:text-red-600 ml-1"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-medium text-gray-600 mb-2">添加成员</h3>
                  <div className="flex flex-wrap gap-1">
                    {users
                      .filter((u) => !(members[g.id] || []).find((m) => m.id === u.id))
                      .map((u) => (
                        <button
                          key={u.id}
                          onClick={() => handleAddMember(g.id, u.id)}
                          className="text-xs border border-gray-200 bg-white rounded px-2 py-1 hover:bg-blue-50 hover:border-blue-300"
                        >
                          {u.display_name || u.username}
                        </button>
                      ))}
                    {users.filter((u) => !(members[g.id] || []).find((m) => m.id === u.id)).length === 0 && (
                      <p className="text-xs text-gray-400">所有用户已是成员</p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
