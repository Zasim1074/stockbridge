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

const titleCase = (value: string) => value.replaceAll(".", " ").replaceAll("_", " ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/\b\w/g, (letter) => letter.toUpperCase());
const shortReference = (value: string) => value.length > 16 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value;
const detailText = (key: string, value: unknown) => `${titleCase(key)}: ${typeof value === "boolean" ? (value ? "Yes" : "No") : String(value)}`;

export default function Audit() {
  const audit = useQuery({
    queryKey: ["audit-log"],
    queryFn: async () => (await api.get("/api/v1/audit")).data as AuditEntry[],
  });
  return <>
    <div className="page-heading"><div><p>Administration</p><h1>Audit log</h1></div></div>
    <section className="panel audit-panel">
      <div className="panel-heading"><div><span>Traceability</span><h2>{audit.data?.length ?? 0} recorded events</h2></div></div>
      {audit.isLoading ? <div className="loading">Loading audit history...</div>
        : audit.error ? <div className="error-box" role="alert">{apiErrorMessage(audit.error, "Unable to load audit history.")}</div>
        : !audit.data?.length ? <div className="empty">No recorded activity.</div>
        : <div className="table-wrap"><table><thead><tr><th>Time</th><th>Activity</th><th>Record</th><th>Reference</th><th>Change details</th></tr></thead>
          <tbody>{audit.data.map((entry) => <tr key={entry.id}>
            <td><time>{new Date(entry.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</time></td>
            <td><strong>{titleCase(entry.action)}</strong></td>
            <td><span className="badge draft">{titleCase(entry.entity_type)}</span></td><td><code title={entry.entity_id}>{shortReference(entry.entity_id)}</code></td>
            <td><div className="audit-details">{Object.entries(entry.details ?? {}).length ? Object.entries(entry.details).map(([key, value]) => <span key={key}>{detailText(key, value)}</span>) : <span className="muted">No additional changes</span>}</div></td>
          </tr>)}</tbody></table></div>}
    </section>
  </>;
}
