import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api, apiErrorMessage } from "../services/apiClient";
import Modal from "../components/Modal";
import { queryKeys } from "../config/queryKeys";
import { statusVariant } from "../utils/status";

type UserRole = "owner" | "purchase_manager" | "inventory_manager" | "sales_manager" | "accountant" | "warehouse_staff" | "delivery_person" | "salesperson" | "customer";
type ManagedUser = { id: string; email: string; full_name: string; role: UserRole; is_active: boolean };
type UserForm = { full_name: string; role: UserRole; is_active: boolean };

const roles: Array<{ value: UserRole; label: string }> = [
  { value: "owner", label: "Owner" },
  { value: "purchase_manager", label: "Purchase manager" },
  { value: "inventory_manager", label: "Inventory manager" },
  { value: "sales_manager", label: "Sales manager" },
  { value: "accountant", label: "Accountant" },
  { value: "warehouse_staff", label: "Warehouse staff" },
  { value: "delivery_person", label: "Delivery person" },
  { value: "salesperson", label: "Salesperson" },
  { value: "customer", label: "Customer" },
];

export default function Users() {
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<ManagedUser | null>(null);
  const queryClient = useQueryClient();
  const users = useQuery({
    queryKey: queryKeys.users,
    queryFn: async () => (await api.get("/api/v1/users")).data as ManagedUser[],
  });
  const save = useMutation({
    mutationFn: async (form: FormData): Promise<void> => {
      if (editing) {
        await api.put(`/api/v1/users/${editing.id}`, {
          full_name: String(form.get("full_name")),
          role: String(form.get("role")) as UserRole,
          is_active: form.get("is_active") === "on",
        } satisfies UserForm);
        return;
      }
      await api.post("/api/v1/users", {
        email: String(form.get("email")),
        full_name: String(form.get("full_name")),
        password: String(form.get("password")),
        role: String(form.get("role")),
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.users });
      setCreating(false);
      setEditing(null);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }

  return <>
    <div className="page-heading"><div><p>Administration</p><h1>Users</h1></div>
      <button className="primary" onClick={() => { setEditing(null); save.reset(); setCreating(true); }}><Plus size={17} />New user</button>
    </div>
    <section className="panel">
      {users.isLoading ? <div className="loading">Loading users...</div>
        : users.error ? <div className="error-box" role="alert">{apiErrorMessage(users.error, "Unable to load users.")}</div>
        : !users.data?.length ? <div className="empty">No team members found.</div>
        : <div className="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>{users.data.map((user) => <tr key={user.id}>
            <td><strong>{user.full_name}</strong></td><td>{user.email}</td>
            <td>{roles.find((role) => role.value === user.role)?.label ?? user.role}</td>
            <td><span className={`badge ${statusVariant(user.is_active ? "active" : "inactive")}`}>{user.is_active ? "Active" : "Inactive"}</span></td>
            <td className="row-actions"><button onClick={() => { save.reset(); setCreating(false); setEditing(user); }}>Edit access</button></td>
          </tr>)}</tbody></table></div>}
    </section>
    {(creating || editing) && <Modal title={editing ? `Edit ${editing.full_name}` : "Create user"} onClose={() => { setCreating(false); setEditing(null); }}>
      <form className="workflow-form" onSubmit={submit}>
        {!editing && <label>Email<input name="email" type="email" autoComplete="email" required /></label>}
        <label>Full name<input name="full_name" minLength={2} defaultValue={editing?.full_name} required /></label>
        {!editing && <label>Temporary password<input name="password" type="password" minLength={12} autoComplete="new-password" required /><span className="form-hint">Use at least 12 characters. Share credentials securely.</span></label>}
        <label>Role<select name="role" defaultValue={editing?.role ?? "salesperson"}>{roles.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}</select></label>
        {editing && <label className="checkbox-field"><input name="is_active" type="checkbox" defaultChecked={editing.is_active} />Active account</label>}
        {save.error && <div className="form-error" role="alert">{apiErrorMessage(save.error, "Unable to save user.")}</div>}
        <div className="modal-actions"><button type="submit" className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : editing ? "Save changes" : "Create user"}</button></div>
      </form>
    </Modal>}
  </>;
}
