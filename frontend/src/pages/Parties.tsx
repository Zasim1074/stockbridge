import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Plus, Search } from "lucide-react";
import { api } from "../api";
import type { Party } from "../types";

export default function Parties() {
  const [search, setSearch] = useState("");
  const [show, setShow] = useState(false);
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["parties", search],
    queryFn: async () => (await api.get("/api/v1/parties", { params: { search } })).data,
  });
  const create = useMutation({
    mutationFn: (party: Partial<Party>) => api.post("/api/v1/parties", party),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["parties"] }); setShow(false); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    create.mutate({
      code: String(form.get("code")), name: String(form.get("name")), kind: String(form.get("kind")) as Party["kind"],
      credit_limit: Number(form.get("credit_limit")), credit_days: Number(form.get("credit_days")),
    });
  }
  return (
    <>
      <div className="page-heading"><div><p>Master data</p><h1>Parties</h1></div><button className="primary" onClick={() => setShow(true)}><Plus size={17} />New party</button></div>
      <section className="panel">
        <div className="toolbar"><div className="search"><Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search parties" /></div></div>
        {isLoading ? <div className="loading">Loading...</div> : (
          <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Credit limit</th><th>Credit days</th><th>Status</th></tr></thead>
            <tbody>{data.items.map((party: Party) => <tr key={party.id}><td>{party.code}</td><td><strong>{party.name}</strong></td><td><span className="badge">{party.kind}</span></td><td>₹{party.credit_limit}</td><td>{party.credit_days}</td><td>{party.is_active ? "Active" : "Inactive"}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>
      {show && <div className="modal-backdrop" onMouseDown={() => setShow(false)}><form className="modal" onSubmit={submit} onMouseDown={(e) => e.stopPropagation()}>
        <h2>Create party</h2><label>Code<input name="code" required /></label><label>Name<input name="name" required /></label>
        <label>Type<select name="kind"><option value="customer">Customer</option><option value="supplier">Supplier</option><option value="both">Both</option></select></label>
        <label>Credit limit<input name="credit_limit" type="number" min="0" defaultValue="0" /></label><label>Credit days<input name="credit_days" type="number" min="0" defaultValue="0" /></label>
        <div className="modal-actions"><button type="button" onClick={() => setShow(false)}>Cancel</button><button className="primary" disabled={create.isPending}>{create.isPending ? "Saving..." : "Create"}</button></div>
      </form></div>}
    </>
  );
}
