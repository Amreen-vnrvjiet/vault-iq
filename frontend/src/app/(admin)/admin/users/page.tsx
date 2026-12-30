"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Building2, Plus, UserCheck, UserX } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  PageHeader,
  Select,
  SkeletonRow,
} from "@/components/ui/primitives";
import { formatDate } from "@/lib/formatters";
import { adminService } from "@/lib/services";
import type { Department, UserProfile, UserRole } from "@/types";

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [newDeptName, setNewDeptName] = useState("");
  const [creatingDept, setCreatingDept] = useState(false);

  const [showCreateUser, setShowCreateUser] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [employeeCode, setEmployeeCode] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("employee");
  const [deptId, setDeptId] = useState("");
  const [creatingUser, setCreatingUser] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [userList, deptList] = await Promise.all([
        adminService.listUsers(),
        adminService.listDepartments(),
      ]);
      setUsers(userList);
      setDepartments(deptList);
      if (deptList[0] && !deptId) setDeptId(deptList[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users and departments.");
    } finally {
      setLoading(false);
    }
  }, [deptId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function toggleStatus(user: UserProfile) {
    setBusyId(user.id);
    setError(null);
    try {
      await adminService.updateUser(user.id, {
        status: user.status === "active" ? "suspended" : "active",
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update account status.");
    } finally {
      setBusyId(null);
    }
  }

  async function changeRole(userId: string, nextRole: UserRole) {
    setBusyId(userId);
    setError(null);
    try {
      await adminService.updateUser(userId, { role: nextRole });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleCreateDept(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!newDeptName.trim()) return;
    setCreatingDept(true);
    setError(null);
    try {
      await adminService.createDepartment(newDeptName.trim());
      setNewDeptName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create department.");
    } finally {
      setCreatingDept(false);
    }
  }

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim() || !email.trim() || !employeeCode.trim() || !password || !deptId) {
      setError("All user fields are required.");
      return;
    }
    setCreatingUser(true);
    setError(null);
    try {
      await adminService.createUser({
        name: name.trim(),
        email: email.trim(),
        employee_code: employeeCode.trim(),
        password,
        role,
        department_id: deptId,
      });
      setName("");
      setEmail("");
      setEmployeeCode("");
      setPassword("");
      setShowCreateUser(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user.");
    } finally {
      setCreatingUser(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Identity & Access"
        title="Users, Roles & Departments"
        subtitle="Manage employee accounts, V1 roles (employee/admin), department assignments, and suspensions."
        action={
          <Button onClick={() => setShowCreateUser((prev) => !prev)}>
            <Plus className="h-4 w-4" /> {showCreateUser ? "Close Form" : "Add User"}
          </Button>
        }
      />

      {error && (
        <div className="rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] px-4 py-3 text-xs text-[var(--danger)]">
          {error}
        </div>
      )}

      {showCreateUser && (
        <Card>
          <CardHeader title="Create User Account" description="Passwords are hashed server-side; never logged or returned." />
          <form onSubmit={handleCreateUser} className="grid gap-4 p-5 sm:grid-cols-3">
            <div>
              <FieldLabel htmlFor="u-name">Full name</FieldLabel>
              <Input id="u-name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <FieldLabel htmlFor="u-code">Employee code</FieldLabel>
              <Input id="u-code" placeholder="emp_010" value={employeeCode} onChange={(e) => setEmployeeCode(e.target.value)} />
            </div>
            <div>
              <FieldLabel htmlFor="u-email">Work email</FieldLabel>
              <Input id="u-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <FieldLabel htmlFor="u-pass">Initial password</FieldLabel>
              <Input id="u-pass" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div>
              <FieldLabel htmlFor="u-role">Role</FieldLabel>
              <Select id="u-role" value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
                <option value="employee">Employee</option>
                <option value="admin">Administrator</option>
              </Select>
            </div>
            <div>
              <FieldLabel htmlFor="u-dept">Department</FieldLabel>
              <Select id="u-dept" value={deptId} onChange={(e) => setDeptId(e.target.value)}>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </Select>
            </div>
            <div className="sm:col-span-3 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowCreateUser(false)}>Cancel</Button>
              <Button type="submit" loading={creatingUser}>Create User</Button>
            </div>
          </form>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader title="Directory" description={`${users.length} accounts registered.`} />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-5 py-3">User</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {loading ? (
                  <>
                    <SkeletonRow cols={5} />
                    <SkeletonRow cols={5} />
                  </>
                ) : (
                  users.map((u) => (
                    <tr key={u.id} className="hover:bg-[var(--surface-hover)]">
                      <td className="px-5 py-3.5">
                        <p className="text-xs font-semibold text-[var(--text-primary)]">{u.name}</p>
                        <p className="font-mono text-[10px] text-[var(--text-muted)]">
                          {u.employee_code} · {u.email}
                        </p>
                      </td>
                      <td className="px-4 py-3.5 text-xs text-[var(--text-secondary)]">
                        {u.department_name}
                      </td>
                      <td className="px-4 py-3.5">
                        <Select
                          aria-label={`Role for ${u.name}`}
                          value={u.role}
                          disabled={busyId === u.id}
                          onChange={(e) => changeRole(u.id, e.target.value as UserRole)}
                          className="h-8 w-28 text-xs"
                        >
                          <option value="employee">Employee</option>
                          <option value="admin">Admin</option>
                        </Select>
                      </td>
                      <td className="px-4 py-3.5">
                        <Badge tone={u.status === "active" ? "success" : "danger"}>
                          {u.status === "active" ? "Active" : "Suspended"}
                        </Badge>
                        <p className="mt-0.5 text-[10px] text-[var(--text-muted)]">
                          Since {formatDate(u.created_at)}
                        </p>
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <Button
                          size="sm"
                          variant={u.status === "active" ? "danger" : "secondary"}
                          loading={busyId === u.id}
                          onClick={() => toggleStatus(u)}
                        >
                          {u.status === "active" ? (
                            <>
                              <UserX className="h-3.5 w-3.5" /> Suspend
                            </>
                          ) : (
                            <>
                              <UserCheck className="h-3.5 w-3.5" /> Reactivate
                            </>
                          )}
                        </Button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader title="Departments" description="Used for group policy assignments." />
          <div className="space-y-4 p-5">
            <div className="space-y-2">
              {departments.map((d) => (
                <div
                  key={d.id}
                  className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2 font-medium text-[var(--text-primary)]">
                    <Building2 className="h-3.5 w-3.5 text-[var(--accent)]" />
                    <span>{d.name}</span>
                  </div>
                  <span className="font-mono text-[10px] text-[var(--text-muted)]">{d.id}</span>
                </div>
              ))}
            </div>

            <form onSubmit={handleCreateDept} className="space-y-2 border-t border-[var(--border)] pt-4">
              <FieldLabel htmlFor="dept-name">Add department</FieldLabel>
              <div className="flex gap-2">
                <Input
                  id="dept-name"
                  placeholder="e.g., Legal"
                  value={newDeptName}
                  onChange={(e) => setNewDeptName(e.target.value)}
                />
                <Button type="submit" size="sm" loading={creatingDept}>
                  Add
                </Button>
              </div>
            </form>
          </div>
        </Card>
      </div>
    </div>
  );
}
