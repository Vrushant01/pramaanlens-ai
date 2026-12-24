import React, { useCallback, useEffect, useState } from 'react';
import { Eye, EyeOff, KeyRound, RefreshCw, UserCheck, UserPlus, UserX } from 'lucide-react';
import {
  createAdminUser,
  fetchAdminUsers,
  resetUserPassword,
  setUserActiveStatus,
  setUserRole,
} from '../api';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/ToastProvider';
import { formatStatusLabel, formatTimestampLocal } from '../design/formatters';
import type { UserPublicItem, UserRole } from '../types';

interface AdminUsersPageProps {
  currentUserId: string;
  isPublicDemo?: boolean;
}

export const AdminUsersPage: React.FC<AdminUsersPageProps> = ({ currentUserId, isPublicDemo = false }) => {
  const [users, setUsers] = useState<UserPublicItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<UserRole>('screening_officer');
  const [password, setPassword] = useState('');
  const [showCreatePw, setShowCreatePw] = useState(false);
  const [creating, setCreating] = useState(false);

  const [resetTarget, setResetTarget] = useState<UserPublicItem | null>(null);
  const [tempPassword, setTempPassword] = useState('');
  const [showResetPw, setShowResetPw] = useState(false);
  const [resetting, setResetting] = useState(false);
  const { pushToast } = useToast();

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setUsers(await fetchAdminUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setCreating(true);
    try {
      const created = await createAdminUser({
        username,
        full_name: fullName,
        role,
        password,
        is_active: true,
      });
      setUsername('');
      setFullName('');
      setPassword('');
      setNotice(`Created account '${created.username}' (${formatStatusLabel(created.role)}).`);
      pushToast(`Created user '${created.username}'.`, 'success');
      await loadUsers();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to create user.';
      setError(msg);
      pushToast(msg, 'error');
    } finally {
      setCreating(false);
    }
  };

  const handleToggleStatus = async (u: UserPublicItem) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await setUserActiveStatus(u.id, !u.is_active);
      const statusMsg = `Account '${updated.username}' is now ${updated.is_active ? 'Active' : 'Deactivated (sessions revoked)'}.`;
      setNotice(statusMsg);
      pushToast(statusMsg, updated.is_active ? 'success' : 'warning');
      await loadUsers();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to change user status.';
      setError(msg);
      pushToast(msg, 'error');
    }
  };

  const handleRoleChange = async (u: UserPublicItem, nextRole: UserRole) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await setUserRole(u.id, nextRole);
      const roleMsg = `Updated '${updated.username}' role to ${formatStatusLabel(updated.role)}.`;
      setNotice(roleMsg);
      pushToast(roleMsg, 'success');
      await loadUsers();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to update role.';
      setError(msg);
      pushToast(msg, 'error');
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    setError(null);
    setNotice(null);
    setResetting(true);
    try {
      await resetUserPassword(resetTarget.id, tempPassword);
      const resetMsg = `Issued temporary password for '${resetTarget.username}'. User must update it on next login.`;
      setNotice(resetMsg);
      pushToast(resetMsg, 'success');
      setResetTarget(null);
      setTempPassword('');
      await loadUsers();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Password reset failed.';
      setError(msg);
      pushToast(msg, 'error');
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="space-y-4 text-xs">
      {isPublicDemo && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 px-3.5 py-2.5 text-[#3730A3]">
          Demonstration Administrator showcase: directory lists public demonstration accounts only. Creating, updating,
          deactivating, or resetting accounts is disabled.
        </div>
      )}
      {error && (
        <div role="alert" className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-[#B91C1C]">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-[#A7F3D0] bg-[#ECFDF5] px-3.5 py-2.5 text-[#047857]">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <Panel
          title="Provision Account"
          subtitle="Choose a role to set access."
          className="xl:col-span-4"
        >
          <form onSubmit={handleCreate} className="space-y-3">
            <div>
              <label htmlFor="new-username" className="block font-semibold text-[#334155] mb-1">
                Username
              </label>
              <input
                id="new-username"
                type="text"
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. officer_meera"
                className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2"
              />
            </div>
            <div>
              <label htmlFor="new-fullname" className="block font-semibold text-[#334155] mb-1">
                Full Name
              </label>
              <input
                id="new-fullname"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Meera Patel"
                className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2"
              />
            </div>
            <div>
              <label htmlFor="new-role" className="block font-semibold text-[#334155] mb-1">
                Role Assignment
              </label>
              <select
                id="new-role"
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2 bg-white"
              >
                <option value="screening_officer">Screening Officer (own cases &amp; intake)</option>
                <option value="reviewer">Reviewer (inspect &amp; record decisions)</option>
                <option value="administrator">Administrator (full access &amp; users)</option>
              </select>
            </div>
            <div>
              <label htmlFor="new-password" className="block font-semibold text-[#334155] mb-1">
                Initial Password (min 10 chars, letters + digit/symbol)
              </label>
              <div className="relative">
                <input
                  id="new-password"
                  type={showCreatePw ? 'text' : 'password'}
                  required
                  minLength={10}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-[#CDD0DE] pl-3 pr-9 py-2"
                />
                <button
                  type="button"
                  onClick={() => setShowCreatePw((v) => !v)}
                  aria-label={showCreatePw ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[#60677C] hover:text-[#1C2030] cursor-pointer"
                >
                  {showCreatePw ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>
            <button
              type="submit"
              disabled={creating || isPublicDemo}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] py-2.5 px-3 font-semibold text-white cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              <UserPlus className="w-3.5 h-3.5" aria-hidden="true" />
              {creating ? 'Creating Account...' : 'Create Account'}
            </button>
          </form>
        </Panel>

        <Panel
          title={`Account & Role Directory (${users.length})`}
          subtitle="Deactivation signs the user out immediately."
          className="xl:col-span-8"
          action={
            <button
              type="button"
              onClick={() => void loadUsers()}
              className="inline-flex items-center gap-1 rounded-lg border border-[#CDD0DE] bg-white px-2.5 py-1 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer transition-colors"
            >
              <RefreshCw className="w-3 h-3" aria-hidden="true" />
              Refresh
            </button>
          }
        >
          {loading ? (
            <p className="text-[#60677C] py-4">Loading user directory...</p>
          ) : (
            <div className="overflow-x-auto border border-[#E6E5EF] rounded-xl">
              <table className="min-w-full divide-y divide-[#E6E5EF] text-left">
                <thead className="bg-[#F8F8FC] text-[11px] uppercase tracking-wider text-[#60677C]">
                  <tr>
                    <th className="py-2.5 px-2.5">Account</th>
                    <th className="py-2.5 px-2">Role</th>
                    <th className="py-2.5 px-2">Status</th>
                    <th className="py-2.5 px-2 whitespace-nowrap">Last Sign-In</th>
                    <th className="py-2.5 px-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6E5EF] bg-white">
                  {users.map((u) => {
                    const isSelf = u.id === currentUserId;
                    return (
                      <tr key={u.id} className="hover:bg-[#F8F8FC] transition-colors">
                        <td className="py-2.5 px-2.5">
                          <div className="font-semibold text-[#1C2030] flex flex-wrap items-center gap-1">
                            <span>{u.full_name}</span>
                            {isSelf && (
                              <span className="rounded-full bg-[#F3F2FF] border border-[#C7D2FE] px-1.5 py-0.5 text-[11px] text-[#4338CA]">
                                You
                              </span>
                            )}
                            {u.is_demo && (
                              <span className="rounded-full bg-[#F1F5F9] border border-[#E6E5EF] px-1.5 py-0.5 text-[11px] text-[#60677C]">
                                Demo
                              </span>
                            )}
                          </div>
                          <div className="font-mono text-[12px] text-[#60677C]">@{u.username}</div>
                        </td>
                        <td className="py-2.5 px-2">
                          <select
                            aria-label={`Role for ${u.username}`}
                            disabled={isSelf || isPublicDemo}
                            value={u.role}
                            onChange={(e) => void handleRoleChange(u, e.target.value as UserRole)}
                            className="max-w-[132px] rounded-lg border border-[#CDD0DE] bg-white px-2 py-1 text-xs disabled:opacity-60"
                          >
                            <option value="administrator">Administrator</option>
                            <option value="screening_officer">Screening Officer</option>
                            <option value="reviewer">Reviewer</option>
                          </select>
                        </td>
                        <td className="py-2.5 px-2">
                          <StatusBadge
                            label={u.is_active ? 'Active' : 'Deactivated'}
                            raw
                            tone={u.is_active ? 'success' : 'danger'}
                          />
                        </td>
                        <td className="py-2.5 px-2 text-[12px] text-[#60677C]">
                          {u.last_login_at ? formatTimestampLocal(u.last_login_at) : 'Never'}
                        </td>
                        <td className="py-2.5 px-2.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              disabled={isPublicDemo}
                              onClick={() => {
                                setResetTarget(u);
                                setTempPassword('');
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#CDD0DE] bg-white px-2 py-1 text-[12px] font-medium text-[#1C2030] hover:bg-[#F8F8FC] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                            >
                              <KeyRound className="w-3 h-3 text-[#4338CA]" aria-hidden="true" />
                              Reset PW
                            </button>
                            <button
                              type="button"
                              disabled={isPublicDemo || (isSelf && u.is_active)}
                              onClick={() => void handleToggleStatus(u)}
                              className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[12px] font-medium cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                                u.is_active
                                  ? 'border-[#FECACA] text-[#B91C1C] hover:bg-[#FEF2F2]'
                                  : 'border-[#A7F3D0] text-[#047857] hover:bg-[#ECFDF5]'
                              }`}
                            >
                              {u.is_active ? (
                                <>
                                  <UserX className="w-3 h-3" aria-hidden="true" /> Deactivate
                                </>
                              ) : (
                                <>
                                  <UserCheck className="w-3 h-3" aria-hidden="true" /> Activate
                                </>
                              )}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {resetTarget && (
            <form
              onSubmit={handleResetPassword}
              className="mt-4 rounded-lg border border-[#CDD0DE] bg-[#F8F8FC] p-3 flex flex-wrap items-end gap-3"
            >
              <div className="flex-1 min-w-[220px]">
                <label htmlFor="temp-pw-input" className="block font-semibold text-[#1C2030] mb-1">
                  Temporary Password for <span className="font-mono">@{resetTarget.username}</span>
                </label>
                <div className="relative">
                  <input
                    id="temp-pw-input"
                    type={showResetPw ? 'text' : 'password'}
                    required
                    minLength={10}
                    value={tempPassword}
                    onChange={(e) => setTempPassword(e.target.value)}
                    placeholder="Min 10 chars, letters + digit/symbol"
                    className="w-full rounded-lg border border-[#CDD0DE] bg-white pl-2.5 pr-9 py-1.5"
                  />
                  <button
                    type="button"
                    onClick={() => setShowResetPw((v) => !v)}
                    aria-label={showResetPw ? 'Hide temporary password' : 'Show temporary password'}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[#60677C] hover:text-[#1C2030] cursor-pointer"
                  >
                    {showResetPw ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
              <button
                type="submit"
                disabled={resetting}
                className="rounded-lg bg-[#3730A3] hover:bg-[#312E81] px-3 py-1.5 font-semibold text-white cursor-pointer"
              >
                {resetting ? 'Saving...' : 'Confirm Reset'}
              </button>
              <button
                type="button"
                onClick={() => setResetTarget(null)}
                className="rounded-lg border border-[#CDD0DE] bg-white px-3 py-1.5 font-medium text-[#334155] cursor-pointer"
              >
                Cancel
              </button>
            </form>
          )}
        </Panel>
      </div>
    </div>
  );
};
