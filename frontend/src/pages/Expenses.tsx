import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";
import { statusVariant } from "../utils/status";

type Account = { id: string; code: string; name: string; account_type: string };
type Category = { id: string; name: string; account_id: string };
type Expense = {
  id: string;
  number: string;
  category_id: string;
  description: string;
  amount: number;
  expense_date: string;
  method: "cash" | "bank";
  reference?: string | null;
  status: string;
  created_by: string;
};

export default function Expenses({ role = "owner", userId }: { role?: string; userId?: string }) {
  const [categoryName, setCategoryName] = useState("");
  const [accountId, setAccountId] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [expenseDate, setExpenseDate] = useState(new Date().toISOString().slice(0, 10));
  const [method, setMethod] = useState<"cash" | "bank">("bank");
  const [categoryToCreate, setCategoryToCreate] = useState("");
  const [categoryAccountId, setCategoryAccountId] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const client = useQueryClient();
  const canManage = role === "owner" || role === "accountant";
  const canApprove = role === "owner" || ["accountant", "purchase_manager", "sales_manager"].includes(role);
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: async () => (await api.get("/api/v1/accounts")).data as Account[],
  });
  const categories = useQuery({
    queryKey: ["expense-categories"],
    queryFn: async () => (await api.get("/api/v1/expense-categories")).data as Category[],
  });
  const expenses = useQuery({
    queryKey: ["expenses"],
    queryFn: async () => (await api.get("/api/v1/expenses")).data as Expense[],
  });
  const refresh = async () => Promise.all([
    client.invalidateQueries({ queryKey: ["expenses"] }),
    client.invalidateQueries({ queryKey: ["expense-categories"] }),
    client.invalidateQueries({ queryKey: ["reports"] }),
    client.invalidateQueries({ queryKey: ["dashboard"] }),
  ]);
  const createCategory = useMutation({
    mutationFn: async () => api.post("/api/v1/expense-categories", {
      name: categoryToCreate, account_id: categoryAccountId,
    }),
    onSuccess: async () => { setCategoryToCreate(""); await refresh(); },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to create expense category.")),
  });
  const createExpense = useMutation({
    mutationFn: async () => api.post("/api/v1/expenses", {
      category_id: categoryName, description, amount: Number(amount), expense_date: expenseDate, method,
    }),
    onSuccess: async () => { setDescription(""); setAmount(""); setErrorMessage(""); await refresh(); },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to submit expense.")),
  });
  const approveExpense = useMutation({
    mutationFn: async (id: string) => api.post(`/api/v1/expenses/${id}/approve`),
    onSuccess: async () => { setErrorMessage(""); await refresh(); },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to approve expense.")),
  });

  function submitExpense(event: FormEvent) {
    event.preventDefault();
    setErrorMessage("");
    createExpense.mutate();
  }
  function submitCategory(event: FormEvent) {
    event.preventDefault();
    setErrorMessage("");
    createCategory.mutate();
  }

  const expensesByCategory = accounts.data?.filter((item) => item.account_type === "expense") ?? [];
  return (
    <>
      <div className="page-heading"><div><p>Finance</p><h1>Expenses</h1></div></div>
      {errorMessage && <div className="error-box" role="alert">{errorMessage}</div>}
      <div className="form-grid">
        {canManage && <section className="panel">
          <div className="panel-heading"><div><span>Expense workflow</span><h2>Submit for approval</h2></div></div>
          <form className="workflow-form" onSubmit={submitExpense}>
            <label>Category<select required value={categoryName} onChange={(event) => setCategoryName(event.target.value)}>
              <option value="">Select category</option>
              {(categories.data ?? []).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select></label>
            <label>Description<input required minLength={3} maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
            <label>Amount (₹)<input required type="number" min="0.01" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
            <label>Date<input required type="date" value={expenseDate} onChange={(event) => setExpenseDate(event.target.value)} /></label>
            <label>Payment method<select value={method} onChange={(event) => setMethod(event.target.value as "cash" | "bank")}><option value="bank">Bank</option><option value="cash">Cash</option></select></label>
            <div className="modal-actions"><button className="primary" disabled={!categoryName || createExpense.isPending}>{createExpense.isPending ? "Submitting..." : "Submit expense"}</button></div>
          </form>
        </section>}
        {canManage && <section className="panel">
          <div className="panel-heading"><div><span>Setup</span><h2>Expense category</h2></div></div>
          <form className="workflow-form" onSubmit={submitCategory}>
            <label>Category name<input required minLength={2} maxLength={100} value={categoryToCreate} onChange={(event) => setCategoryToCreate(event.target.value)} /></label>
            <label>Expense account<select required value={categoryAccountId} onChange={(event) => setCategoryAccountId(event.target.value)}>
              <option value="">Select account</option>
              {expensesByCategory.map((account) => <option key={account.id} value={account.id}>{account.code} — {account.name}</option>)}
            </select></label>
            <div className="modal-actions"><button disabled={!categoryAccountId || createCategory.isPending}>Create category</button></div>
          </form>
        </section>}
      </div>
      <section className="panel">
        <div className="panel-heading"><div><span>Expense register</span><h2>{expenses.data?.length ?? 0} expenses</h2></div></div>
        {expenses.isLoading ? <div className="loading">Loading expenses...</div> : expenses.error ? (
          <div className="error-box" role="alert">Unable to load expenses.</div>
        ) : !(expenses.data ?? []).length ? <div className="empty">No expenses recorded.</div> : (
          <div className="table-wrap"><table><thead><tr><th>Reference</th><th>Date</th><th>Description</th><th>Amount</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>{expenses.data?.map((expense) => <tr key={expense.id}>
              <td><strong>{expense.number}</strong></td><td>{expense.expense_date}</td><td>{expense.description}</td>
              <td>₹{Number(expense.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
              <td><span className={`badge ${statusVariant(expense.status)}`}>{expense.status}</span></td>
              <td>{canApprove && (role === "owner" || expense.created_by !== userId) && expense.status === "submitted" && <button disabled={approveExpense.isPending} onClick={() => approveExpense.mutate(expense.id)}>Approve and post</button>}</td>
            </tr>)}</tbody>
          </table></div>
        )}
      </section>
    </>
  );
}
