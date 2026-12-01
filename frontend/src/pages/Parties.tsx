import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Plus, Search } from "lucide-react";
import { api } from "../services/apiClient";
import type { Party } from "../types";

export default function Parties({ role = "owner" }: { role?: string }) {
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Party | null>(null);
  const [selected, setSelected] = useState<Party | null>(null);
  const queryClient = useQueryClient();
  const canManage = role === "owner" || ["sales_manager", "purchase_manager"].includes(role);
  const { data, isLoading, error } = useQuery({
    queryKey: ["parties", search],
    queryFn: async () => (await api.get("/api/v1/parties", { params: { search } })).data,
  });
  const create = useMutation({
    mutationFn: ({ id, party }: { id?: string; party: Partial<Party> }) =>
      id ? api.put(`/api/v1/parties/${id}`, party) : api.post("/api/v1/parties", party),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["parties"] });
      setCreating(false);
      setEditing(null);
    },
  });
  const ledger = useQuery({
    queryKey: ["party-ledger", selected?.id],
    queryFn: async () => (await api.get(`/api/v1/parties/${selected?.id}/ledger`)).data,
    enabled: Boolean(selected),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const optional = (key: string) => String(form.get(key) ?? "").trim() || undefined;
    create.mutate({
      id: editing?.id,
      party: {
        code: String(form.get("code")), name: String(form.get("name")),
        kind: String(form.get("kind")) as Party["kind"],
        credit_limit: Number(form.get("credit_limit")), credit_days: Number(form.get("credit_days")),
        gstin: optional("gstin"), email: optional("email"), phone: optional("phone"), address: optional("address"),
      },
    });
  }
  return (
    <>
      <div className="page-heading"><div><p>Master data</p><h1>Parties</h1></div>{canManage && <button className="primary" onClick={() => { setEditing(null); setCreating(true); }}><Plus size={17} />New party</button>}</div>
      <section className="panel">
        <div className="toolbar"><div className="search"><Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search parties" /></div></div>
        {isLoading ? <div className="loading">Loading...</div> : error ? (
          <div className="error-box" role="alert">Unable to load parties.</div>
        ) : (
          <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Credit limit</th><th>Credit days</th><th>Status</th></tr></thead>
            <tbody>{data.items.map((party: Party) => <tr key={party.id}><td>{party.code}</td><td><strong>{party.name}</strong></td><td><span className="badge">{party.kind}</span></td><td>₹{party.credit_limit}</td><td>{party.credit_days}</td><td>{party.is_active ? "Active" : "Inactive"}</td><td className="row-actions"><button onClick={() => setSelected(party)}>Details</button>{canManage && <button onClick={() => { setCreating(false); setEditing(party); }}>Edit</button>}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>
      {(creating || editing) && <div className="modal-backdrop" onMouseDown={() => { setCreating(false); setEditing(null); }}>
        <form className="modal" onSubmit={submit} onMouseDown={(e) => e.stopPropagation()}>
        <h2>{editing ? "Edit party" : "Create party"}</h2>
        <label>Code<input name="code" required defaultValue={editing?.code} /></label>
        <label>Name<input name="name" required defaultValue={editing?.name} /></label>
        <label>Type<select name="kind" defaultValue={editing?.kind ?? "customer"}><option value="customer">Customer</option><option value="supplier">Supplier</option><option value="both">Both</option></select></label>
        <label>GSTIN<input name="gstin" defaultValue={editing?.gstin} /></label>
        <label>Email<input name="email" type="email" defaultValue={editing?.email} /></label>
        <label>Phone<input name="phone" defaultValue={editing?.phone} /></label>
        <label>Address<input name="address" defaultValue={editing?.address} /></label>
        <label>Credit limit<input name="credit_limit" type="number" min="0" defaultValue={editing?.credit_limit ?? 0} /></label>
        <label>Credit days<input name="credit_days" type="number" min="0" defaultValue={editing?.credit_days ?? 0} /></label>
        {create.isError && <div className="form-error" role="alert">Unable to create party. Check the details and try again.</div>}
        <div className="modal-actions">
          <button type="button" onClick={() => { setCreating(false); setEditing(null); }}>Cancel</button>
          <button className="primary" disabled={create.isPending}>{create.isPending ? "Saving..." : editing ? "Save changes" : "Create"}</button>
        </div>
      </form></div>}
      {selected && <div className="modal-backdrop" onMouseDown={() => setSelected(null)}><section className="modal" onMouseDown={(e) => e.stopPropagation()}>
        <h2>{selected.name}</h2><p>{selected.code} · {selected.kind}</p>
        <dl className="detail-list">
          <dt>GSTIN</dt><dd>{selected.gstin || "-"}</dd><dt>Email</dt><dd>{selected.email || "-"}</dd>
          <dt>Phone</dt><dd>{selected.phone || "-"}</dd><dt>Address</dt><dd>{selected.address || "-"}</dd>
          <dt>Credit terms</dt><dd>₹{selected.credit_limit} · {selected.credit_days} days</dd>
        </dl>
        <h3>Ledger activity</h3>
        {ledger.isLoading ? <div className="loading">Loading ledger...</div> : ledger.error ? <div className="error-box" role="alert">Unable to load ledger.</div> :
          ledger.data?.length ? <div className="table-wrap"><table><thead><tr><th>Date</th><th>Reference</th><th>Account</th><th>Debit</th><th>Credit</th></tr></thead><tbody>
            {ledger.data.map((entry: { journal_number: string; date: string; description: string; account_code: string; debit: number; credit: number }, index: number) =>
              <tr key={`${entry.journal_number}-${index}`}><td>{entry.date}</td><td>{entry.description}</td><td>{entry.account_code}</td><td>₹{entry.debit}</td><td>₹{entry.credit}</td></tr>)}
          </tbody></table></div> : <p className="empty">No posted ledger entries.</p>}
        <div className="modal-actions"><button onClick={() => setSelected(null)}>Close</button></div>
      </section></div>}
    </>
  );
}
