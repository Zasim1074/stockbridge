import { useQuery } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";

type AuditEntry = {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  actor_id: string;
  details: Record<string, unknown>;
  created_at: string;
};

export default function Audit() {
  const audit = useQuery({
    queryKey: ["audit-log"],
    queryFn: async () => (await api.get("/api/v1/audit")).data as AuditEntry[],
  });
  return <>
    <div className="page-heading"><div><p>Administration</p><h1>Audit log</h1></div></div>
    <section className="panel">
      {audit.isLoading ? <div className="loading">Loading audit history...</div>
        : audit.error ? <div className="error-box" role="alert">{apiErrorMessage(audit.error, "Unable to load audit history.")}</div>
        : !audit.data?.length ? <div className="empty">No recorded activity.</div>
        : <div className="table-wrap"><table><thead><tr><th>Time</th><th>Action</th><th>Entity</th><th>Reference</th><th>Details</th></tr></thead>
          <tbody>{audit.data.map((entry) => <tr key={entry.id}>
            <td>{new Date(entry.created_at).toLocaleString()}</td>
            <td><span className="badge">{entry.action.replaceAll("_", " ")}</span></td>
            <td>{entry.entity_type}</td><td><code>{entry.entity_id}</code></td>
            <td>{Object.keys(entry.details ?? {}).length ? JSON.stringify(entry.details) : "—"}</td>
          </tr>)}</tbody></table></div>}
    </section>
  </>;
}
