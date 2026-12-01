import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";

export default function Account() {
  const [saved, setSaved] = useState(false);
  const changePassword = useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api.post("/api/v1/auth/change-password", body),
    onSuccess: () => { setSaved(true); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSaved(false);
    changePassword.mutate({
      current_password: String(form.get("current_password")),
      new_password: String(form.get("new_password")),
    });
    event.currentTarget.reset();
  }
  return <>
    <div className="page-heading"><div><p>Account</p><h1>Security</h1></div></div>
    <section className="panel account-panel">
      <form className="workflow-form" onSubmit={submit}>
        <h2>Change password</h2>
        <label>Current password<input name="current_password" type="password" autoComplete="current-password" required /></label>
        <label>New password<input name="new_password" type="password" minLength={12} autoComplete="new-password" required /><span className="form-hint">At least 12 characters. Existing refresh sessions will be revoked.</span></label>
        {saved && <div className="success-message" role="status">Password changed. Sign in again on other devices.</div>}
        {changePassword.error && <div className="form-error" role="alert">{apiErrorMessage(changePassword.error, "Unable to change password.")}</div>}
        <button className="primary" disabled={changePassword.isPending}>{changePassword.isPending ? "Updating..." : "Update password"}</button>
      </form>
    </section>
  </>;
}
