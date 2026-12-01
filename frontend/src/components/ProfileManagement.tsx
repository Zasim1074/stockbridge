import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { KeyRound, LifeBuoy, LogOut, X } from "lucide-react";
import { api, apiErrorMessage } from "../services/apiClient";

export default function ProfileManagement({ user, onSupport, onSignOut, onClose }: {
  user: { role: string; full_name: string; email: string };
  onSupport: () => void;
  onSignOut: () => void;
  onClose: () => void;
}) {
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const changePassword = useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api.post("/api/v1/auth/change-password", body),
    onSuccess: () => setSaved(true),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setSaved(false);
    changePassword.mutate({ current_password: String(values.get("current_password")), new_password: String(values.get("new_password")) }, { onSuccess: () => form.reset() });
  }
  return <><aside className="profile-menu profile-management from-sidebar" role="dialog" aria-modal="true" aria-label="Profile management">
    <div className="profile-management-title"><div><span>Account</span><h2>Profile management</h2></div><button type="button" aria-label="Close profile management" onClick={onClose}><X size={18} /></button></div>
    <div className="profile-menu-head"><span>{(user.full_name || "User").slice(0, 1)}</span><div><strong>{user.full_name || "User"}</strong><small>{user.email || "Email unavailable"}</small></div><em>{user.role?.replaceAll("_", " ") || "User"}</em></div>
    <button type="button" className="profile-setting profile-setting-link" onClick={() => { setSaved(false); setPasswordOpen(true); }}><KeyRound size={17} /><span><strong>Password &amp; security</strong><small>Change your account password</small></span><span aria-hidden="true">›</span></button>
    <div className="profile-menu-actions"><button type="button" onClick={onSupport}><LifeBuoy size={16} />Help &amp; support</button><button type="button" className="profile-signout" onClick={onSignOut}><LogOut size={16} />Sign out</button></div>
  </aside>
    {passwordOpen && <div className="password-modal-backdrop" onMouseDown={() => setPasswordOpen(false)}><section className="password-modal" role="dialog" aria-modal="true" aria-label="Change password" onMouseDown={(event) => event.stopPropagation()}>
      <div className="password-modal-header"><div><span>Account security</span><h2>Change password</h2><p>Use at least 12 characters for your new password.</p></div><button type="button" aria-label="Close password dialog" onClick={() => setPasswordOpen(false)}><X size={18} /></button></div>
      <form className="profile-password" onSubmit={submit}>
        <label>Current password<input name="current_password" type="password" autoComplete="current-password" required /></label>
        <label>New password<input name="new_password" type="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label>
        {saved && <span className="profile-success">Password updated. Sign in again on other devices.</span>}{changePassword.error && <span className="profile-error">{apiErrorMessage(changePassword.error, "Unable to update password.")}</span>}
        <div className="password-modal-actions"><button type="button" onClick={() => setPasswordOpen(false)}>Cancel</button><button className="primary" disabled={changePassword.isPending}>{changePassword.isPending ? "Updating…" : "Update password"}</button></div>
      </form>
    </section></div>}
  </>;
}
