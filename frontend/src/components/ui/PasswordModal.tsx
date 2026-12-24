import React, { useEffect, useState } from 'react';
import { Eye, EyeOff, KeyRound, X } from 'lucide-react';

interface PasswordModalProps {
  open: boolean;
  forced?: boolean;
  onClose: () => void;
  onSubmit: (currentPassword: string, newPassword: string) => Promise<void>;
}

export const PasswordModal: React.FC<PasswordModalProps> = ({
  open,
  forced = false,
  onClose,
  onSubmit,
}) => {
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open || forced) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, forced, onClose]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newPw !== confirmPw) {
      setError('New password and confirmation do not match.');
      return;
    }
    setSaving(true);
    try {
      await onSubmit(currentPw, newPw);
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Password change failed.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#1C2030]/60 backdrop-blur-[2px] p-4 animate-pl-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pw-modal-title"
    >
      <div className="w-full max-w-md rounded-xl border border-[#E6E5EF] bg-white shadow-2xl overflow-hidden animate-pl-scale-in">
        <div className="flex items-center justify-between bg-[#F8F8FC] border-b border-[#E6E5EF] px-5 py-3.5">
          <div className="flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-[#4338CA]" aria-hidden="true" />
            <h2 id="pw-modal-title" className="text-xs font-semibold text-[#1C2030]">
              {forced ? 'Password Update Required' : 'Account Password Settings'}
            </h2>
          </div>
          {!forced && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close password modal"
              className="p-1 rounded-lg text-[#60677C] hover:text-[#1C2030] cursor-pointer transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-3.5 text-xs">
          {forced && (
            <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-[#B45309]">
              An administrator reset your password. Set a new personal password before continuing.
            </div>
          )}
          {error && (
            <div role="alert" className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-[#B91C1C]">
              {error}
            </div>
          )}
          <div>
            <label htmlFor="pw-current" className="block font-semibold text-[#334155] mb-1">
              Current Password
            </label>
            <input
              id="pw-current"
              type={showPasswords ? 'text' : 'password'}
              required
              autoComplete="current-password"
              value={currentPw}
              onChange={(e) => setCurrentPw(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2 text-xs focus:border-[#4338CA] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="pw-new" className="block font-semibold text-[#334155] mb-1">
              New Password (min 10 chars, letters + digit/symbol)
            </label>
            <input
              id="pw-new"
              type={showPasswords ? 'text' : 'password'}
              required
              minLength={10}
              autoComplete="new-password"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2 text-xs focus:border-[#4338CA] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="pw-confirm" className="block font-semibold text-[#334155] mb-1">
              Confirm New Password
            </label>
            <input
              id="pw-confirm"
              type={showPasswords ? 'text' : 'password'}
              required
              minLength={10}
              autoComplete="new-password"
              value={confirmPw}
              onChange={(e) => setConfirmPw(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] px-3 py-2 text-xs focus:border-[#4338CA] focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-between pt-2.5 border-t border-[#E6E5EF]">
            <button
              type="button"
              onClick={() => setShowPasswords((v) => !v)}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#60677C] hover:text-[#1C2030] cursor-pointer"
            >
              {showPasswords ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showPasswords ? 'Hide passwords' : 'Show passwords'}
            </button>
            <div className="flex items-center gap-2">
              {!forced && (
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-lg border border-[#CDD0DE] bg-white px-3 py-1.5 font-medium text-[#334155] hover:bg-[#F8F8FC] cursor-pointer"
                >
                  Cancel
                </button>
              )}
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-[#4338CA] hover:bg-[#3730A3] px-3.5 py-1.5 font-semibold text-white cursor-pointer disabled:opacity-50"
              >
                {saving ? 'Updating...' : 'Update Password'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
