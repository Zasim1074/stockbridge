import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../services/apiClient";
import type { Warehouse } from "../types";

export default function Warehouses({ role = "owner" }: { role?: string }) {
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Warehouse | null>(null);
  const queryClient = useQueryClient();
  const canManage = role === "owner" || role === "inventory_manager";
  const { data = [], isLoading, error } = useQuery({
    queryKey: ["warehouses"],
    queryFn: async () => (await api.get("/api/v1/warehouses")).data,
  });
  const save = useMutation({
    mutationFn: ({ id, values }: { id?: string; values: Partial<Warehouse> }) =>
      id ? api.put(`/api/v1/warehouses/${id}`, values) : api.post("/api/v1/warehouses", values),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["warehouses"] });
      setCreating(false);
      setEditing(null);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    save.mutate({
      id: editing?.id,
      values: {
        code: String(form.get("code")),
        name: String(form.get("name")),
        address: String(form.get("address") ?? "") || undefined,
      },
    });
  }
  return (
    <>
      <div className="page-heading"><div><p>Master data</p><h1>Warehouses</h1></div>
        {canManage && <button className="primary" onClick={() => { setEditing(null); setCreating(true); }}><Plus size={17} />New warehouse</button>}
      </div>
      <section className="panel">
        {isLoading ? <div className="loading">Loading warehouses...</div> : error ? <div className="error-box" role="alert">Unable to load warehouses.</div> :
          <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Address</th><th>Actions</th></tr></thead><tbody>
            {data.map((warehouse: Warehouse) => <tr key={warehouse.id}><td>{warehouse.code}</td><td><strong>{warehouse.name}</strong></td>
              <td>{warehouse.address || "-"}</td><td>{canManage && <button onClick={() => setEditing(warehouse)}>Edit</button>}</td></tr>)}
          </tbody></table></div>}
      </section>
      {(creating || editing) && <div className="modal-backdrop" onMouseDown={() => { setCreating(false); setEditing(null); }}>
        <form className="modal" onSubmit={submit} onMouseDown={(event) => event.stopPropagation()}>
          <h2>{editing ? "Edit warehouse" : "Create warehouse"}</h2>
          <label>Code<input name="code" required defaultValue={editing?.code} /></label>
          <label>Name<input name="name" required defaultValue={editing?.name} /></label>
          <label>Address<input name="address" defaultValue={editing?.address} /></label>
          {save.isError && <div className="form-error" role="alert">Unable to save warehouse.</div>}
          <div className="modal-actions"><button type="button" onClick={() => { setCreating(false); setEditing(null); }}>Cancel</button>
            <button className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : editing ? "Save changes" : "Create"}</button></div>
        </form>
      </div>}
    </>
  );
}
