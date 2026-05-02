"use client";
import { useEffect, useState } from "react";
import { User, adminListUsers, adminCreateUser, adminUpdateUser } from "@/lib/auth-api";
import { useAuth } from "@/lib/context/AuthContext";

export default function AdminUsersPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState("user");
  const [inviteLink, setInviteLink] = useState("");
  const [error, setError] = useState("");

  const fetchUsers = async () => {
    try {
      setLoading(true);
      const data = await adminListUsers();
      setUsers(data);
    } catch {
      setError("无法加载用户列表");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user?.role === "admin") fetchUsers();
    else setLoading(false);
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const result = await adminCreateUser({ username: newUsername, display_name: newDisplayName, role: newRole });
      setInviteLink(result.invite_link);
      setNewUsername("");
      setNewDisplayName("");
      setNewRole("user");
      await fetchUsers();
    } catch (err: any) {
      setError(err.message || "创建失败");
    }
  };

  const handleToggleActive = async (u: User) => {
    try {
      await adminUpdateUser(u.id, { is_active: !u.is_active });
      await fetchUsers();
    } catch {
      setError("更新失败");
    }
  };

  if (user?.role !== "admin") {
    return <p className="text-gray-500 text-center mt-10">仅管理员可访问</p>;
  }

  if (loading) return <p className="text-gray-400 text-center mt-10">加载中...</p>;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">用户管理</h1>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="bg-blue-600 text-white px-4 py-2 rounded text-sm hover:bg-blue-700"
        >
          创建用户
        </button>
      </div>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-white p-4 rounded-lg shadow mb-6">
          <h2 className="font-semibold mb-3">创建新用户</h2>
          <div className="grid grid-cols-3 gap-3 mb-3">
            <input
              type="text"
              placeholder="用户名"
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
              required
            />
            <input
              type="text"
              placeholder="显示名称（可选）"
              value={newDisplayName}
              onChange={(e) => setNewDisplayName(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              className="border border-gray-300 rounded px-3 py-2 text-sm"
            >
              <option value="user">用户</option>
              <option value="admin">管理员</option>
            </select>
          </div>
          <button type="submit" className="bg-green-600 text-white px-4 py-2 rounded text-sm hover:bg-green-700">
            创建
          </button>
          {inviteLink && (
            <div className="mt-3 p-2 bg-green-50 border border-green-200 rounded text-sm">
              <p className="font-medium mb-1">邀请链接：</p>
              <code className="text-xs break-all">{inviteLink}</code>
              <button
                onClick={() => { navigator.clipboard.writeText(inviteLink); }}
                className="ml-2 text-blue-600 hover:text-blue-800"
              >
                复制
              </button>
            </div>
          )}
        </form>
      )}

      <div className="bg-white rounded-lg shadow overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="text-left px-4 py-2">用户名</th>
              <th className="text-left px-4 py-2">显示名称</th>
              <th className="text-left px-4 py-2">角色</th>
              <th className="text-left px-4 py-2">状态</th>
              <th className="text-left px-4 py-2">创建时间</th>
              <th className="text-left px-4 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t border-gray-100">
                <td className="px-4 py-2">{u.username}</td>
                <td className="px-4 py-2">{u.display_name}</td>
                <td className="px-4 py-2">
                  <span className={`text-xs px-2 py-0.5 rounded ${u.role === "admin" ? "bg-purple-100 text-purple-700" : "bg-gray-100 text-gray-700"}`}>
                    {u.role === "admin" ? "管理员" : "用户"}
                  </span>
                </td>
                <td className="px-4 py-2">
                  <span className={`text-xs px-2 py-0.5 rounded ${u.is_active ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"}`}>
                    {u.is_active ? "激活" : "未激活"}
                  </span>
                </td>
                <td className="px-4 py-2 text-gray-500">{u.created_at?.slice(0, 10)}</td>
                <td className="px-4 py-2">
                  <button
                    onClick={() => handleToggleActive(u)}
                    className="text-sm text-blue-600 hover:text-blue-800"
                  >
                    {u.is_active ? "停用" : "启用"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
