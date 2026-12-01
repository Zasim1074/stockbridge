import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";

type Approval = {
  id: string;
  kind: "expense" | "stock_adjustment" | "sales_return" | "purchase_return";
  number: string;
  amount: number | null;
  created_at: string;
  status: string;
  created_by: string;
};

const actionPath: Record<Approval["kind"], (id: string) => string> = {
  expense: (id) => `/api/v1/expenses/${id}/approve`,
  stock_adjustment: (id) => `/api/v1/inventory/adjustments/${id}/approve`,
  sales_return: (id) => `/api/v1/returns/${id}/approve`,
  purchase_return: (id) => `/api/v1/returns/${id}/approve`,
};

export default function Approvals({ role = "owner", userId }: { role?: string; userId?: string }) {
  const [errorMessage, setErrorMessage] = useState("");
  const client = useQueryClient();
  const canApprove = (item: Approval) => {
    if (role === "owner") return true;
    if (item.kind === "expense") {
      return ["accountant", "purchase_manager", "sales_manager"].includes(role) && item.created_by !== userId;
    }
    if (item.kind === "stock_adjustment") {
      return role === "inventory_manager" && item.created_by !== userId;
    }
    if (item.kind === "sales_return") return role === "sales_manager" && item.created_by !== userId;
    return role === "purchase_manager" && item.created_by !== userId;
  };
  const queue = useQuery({
    queryKey: ["approvals"],
    queryFn: async () => (await api.get("/api/v1/approvals")).data as Approval[],
  });
  const approve = useMutation({
    mutationFn: async (item: Approval) => api.post(actionPath[item.kind](item.id)),
    onSuccess: async () => {
      setErrorMessage("");
      await Promise.all([
        client.invalidateQueries({ queryKey: ["approvals"] }),
        client.invalidateQueries({ queryKey: ["expenses"] }),
        client.invalidateQueries({ queryKey: ["returns"] }),
        client.invalidateQueries({ queryKey: ["inventory"] }),
        client.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Approval failed. Check your role and the document state.")),
  });
  return (
    <>
      <div className="page-heading"><div><p>Management</p><h1>Approval queue</h1></div></div>
      {errorMessage && <div className="error-box" role="alert">{errorMessage}</div>}
      <section className="panel">
        <div className="panel-heading"><div><span>Awaiting review</span><h2>{queue.data?.length ?? 0} pending approvals</h2></div></div>
        {queue.isLoading ? <div className="loading">Loading approvals...</div> : queue.error ? (
          <div className="error-box" role="alert">Unable to load approval queue.</div>
        ) : !(queue.data ?? []).length ? <div className="empty">No approvals are waiting.</div> : (
          <div className="table-wrap"><table><thead><tr><th>Reference</th><th>Type</th><th>Submitted</th><th>Amount</th><th>Action</th></tr></thead>
            <tbody>{queue.data?.map((item) => <tr key={`${item.kind}-${item.id}`}>
              <td><strong>{item.number}</strong></td>
              <td>{item.kind.replaceAll("_", " ")}</td>
              <td>{new Date(item.created_at).toLocaleDateString()}</td>
              <td>{item.amount == null ? "—" : `₹${Number(item.amount).toLocaleString("en-IN")}`}</td>
              <td>{canApprove(item) && <button disabled={approve.isPending} onClick={() => approve.mutate(item)}>Approve and post</button>}</td>
            </tr>)}</tbody>
          </table></div>
        )}
      </section>
    </>
  );
}
