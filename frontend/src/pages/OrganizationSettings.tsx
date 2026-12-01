import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";
import { queryKeys } from "../config/queryKeys";

type Organization = { id: string; name: string; gstin: string | null; timezone: string };

export default function OrganizationSettings() {
  const [saved, setSaved] = useState(false);
  const queryClient = useQueryClient();
  const organization = useQuery({
    queryKey: queryKeys.organization,
    queryFn: async () => (await api.get("/api/v1/organization")).data as Organization,
  });
  const save = useMutation({
    mutationFn: async (data: Omit<Organization, "id">) => api.put("/api/v1/organization", data),
    onSuccess: async () => {
      setSaved(true);
      await queryClient.invalidateQueries({ queryKey: queryKeys.organization });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSaved(false);
    save.mutate({
      name: String(form.get("name")),
      gstin: String(form.get("gstin") ?? "").trim() || null,
      timezone: String(form.get("timezone")),
    });
  }

  return <>
    <div className="page-heading"><div><p>Administration</p><h1>Organization settings</h1></div></div>
    <section className="panel">
      {organization.isLoading ? <div className="loading" role="status">Loading organization settings...</div>
        : organization.error ? <div className="error-box" role="alert">{apiErrorMessage(organization.error, "Unable to load organization settings.")}</div>
        : <form className="workflow-form" onSubmit={submit}>
          <label>Company name<input name="name" minLength={2} maxLength={160} defaultValue={organization.data?.name} required /></label>
          <label>GSTIN (optional)<input name="gstin" minLength={15} maxLength={15} pattern="[0-9A-Za-z]{15}" defaultValue={organization.data?.gstin ?? ""} /></label>
          <span className="form-hint">Use the company's 15-character GST registration number.</span>
          <label>Timezone<input name="timezone" maxLength={50} defaultValue={organization.data?.timezone} placeholder="Asia/Kolkata" required /></label>
          <span className="form-hint">Enter an IANA timezone, for example Asia/Kolkata or America/New_York.</span>
          {save.error && <div className="form-error" role="alert">{apiErrorMessage(save.error, "Unable to save organization settings.")}</div>}
          {saved && <p role="status">Organization settings saved.</p>}
          <div className="modal-actions"><button type="submit" className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : "Save settings"}</button></div>
        </form>}
    </section>
  </>;
}
