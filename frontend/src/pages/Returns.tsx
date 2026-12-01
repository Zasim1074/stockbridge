import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";
import Modal from "../components/Modal";
import { queryKeys } from "../config/queryKeys";
import { statusVariant } from "../utils/status";

type ReturnKind = "sales" | "purchase";
type InvoiceItem = { id: string; product_id: string; quantity: number; unit_price: number; tax_rate: number };
type Invoice = { id: string; number: string; party_id: string; outstanding: number; items: InvoiceItem[] };
type ReturnItem = { id: string; invoice_item_id: string; product_id: string; quantity: number; disposition: string; inspection_note?: string | null };
type ReturnDocument = {
  id: string; number: string; invoice_id: string; status: string; reason: string;
  total: number; applied_amount: number; refunded_amount: number; created_by: string; items: ReturnItem[];
};
type Product = { id: string; sku: string; name: string };

export default function Returns({ kind, role = "owner", userId }: { kind: ReturnKind; role?: string; userId?: string }) {
  const [creating, setCreating] = useState(false);
  const [invoiceId, setInvoiceId] = useState("");
  const [reason, setReason] = useState("");
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [inspection, setInspection] = useState<ReturnDocument | null>(null);
  const [refund, setRefund] = useState<ReturnDocument | null>(null);
  const [refundAmount, setRefundAmount] = useState("");
  const [refundMethod, setRefundMethod] = useState<"cash" | "bank">("bank");
  const [errorMessage, setErrorMessage] = useState("");
  const queryClient = useQueryClient();
  const canCreate = role === "owner" || role === (kind === "sales" ? "sales_manager" : "purchase_manager");
  const canInspect = role === "owner" || role === "inventory_manager";
  const canApprove = role === "owner" || role === (kind === "sales" ? "sales_manager" : "purchase_manager");
  const canRefund = role === "owner" || role === "accountant";
  const invoices = useQuery({
    queryKey: queryKeys.invoices(kind),
    queryFn: async () => (await api.get("/api/v1/invoices", { params: { kind } })).data as Invoice[],
  });
  const documents = useQuery({
    queryKey: queryKeys.returns,
    queryFn: async () => (await api.get("/api/v1/returns")).data as ReturnDocument[],
  });
  const products = useQuery({
    queryKey: queryKeys.products,
    queryFn: async () => (await api.get("/api/v1/products", { params: { size: 100 } })).data.items as Product[],
  });
  const invoice = invoices.data?.find((row) => row.id === invoiceId);
  const saveReturn = useMutation({
    mutationFn: async () => api.post(`/api/v1/returns/${kind}`, {
      invoice_id: invoiceId,
      reason,
      items: invoice?.items
        .filter((item) => Number(quantities[item.id] ?? 0) > 0)
        .map((item) => ({ invoice_item_id: item.id, quantity: Number(quantities[item.id]) })),
    }),
    onSuccess: async () => {
      setCreating(false);
      setInvoiceId("");
      setReason("");
      setQuantities({});
      await refresh();
    },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to create return.")),
  });
  const inspectReturn = useMutation({
    mutationFn: async (document: ReturnDocument) => api.post(`/api/v1/returns/${document.id}/inspect`, {
      items: document.items.map((item) => ({
        return_item_id: item.id,
        disposition: kind === "sales" ? item.disposition : "resalable",
        inspection_note: item.inspection_note || null,
      })),
    }),
    onSuccess: async () => { setInspection(null); await refresh(); },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to save inspection.")),
  });
  const approveReturn = useMutation({
    mutationFn: (id: string) => api.post(`/api/v1/returns/${id}/approve`),
    onSuccess: refresh,
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to approve return.")),
  });
  const refundReturn = useMutation({
    mutationFn: (document: ReturnDocument) => api.post(`/api/v1/returns/${document.id}/refund`, {
      amount: Number(refundAmount),
      method: refundMethod,
    }),
    onSuccess: async () => { setRefund(null); setRefundAmount(""); await refresh(); },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to refund customer credit.")),
  });
  async function refresh() {
    setErrorMessage("");
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.returns }),
      queryClient.invalidateQueries({ queryKey: queryKeys.invoices(kind) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.inventory }),
      queryClient.invalidateQueries({ queryKey: queryKeys.dashboard }),
    ]);
  }
  function submitReturn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!invoice || !invoice.items.some((item) => Number(quantities[item.id] ?? 0) > 0)) {
      setErrorMessage("Select an invoice and enter a return quantity.");
      return;
    }
    saveReturn.mutate();
  }
  const eligibleInvoices = invoices.data ?? [];
  const productName = (id: string) => products.data?.find((product) => product.id === id)?.name ?? id.slice(0, 8);

  return <>
    <div className="page-heading">
      <div><p>Operations</p><h1>{kind === "sales" ? "Sales returns / credit notes" : "Purchase returns / debit notes"}</h1></div>
      {canCreate && <button className="primary" onClick={() => { setErrorMessage(""); setCreating(true); }}>Create return</button>}
    </div>
    {errorMessage && <div className="error-box" role="alert">{errorMessage}</div>}
    <section className="panel">
      {documents.isLoading || invoices.isLoading ? <div className="loading">Loading returns...</div>
        : documents.error || invoices.error ? <div className="error-box" role="alert">Unable to load invoices or returns.</div>
        : !documents.data?.filter((document) => document.number.startsWith(kind === "sales" ? "CN-" : "DN-")).length
          ? <div className="empty">No {kind} returns yet.</div>
          : <div className="table-wrap"><table><thead><tr><th>Note</th><th>Source invoice</th><th>Items</th><th>Total</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>{documents.data.filter((document) => document.number.startsWith(kind === "sales" ? "CN-" : "DN-")).map((document) => {
              const creditAvailable = document.total - document.applied_amount - document.refunded_amount;
              return <tr key={document.id}>
                <td><strong>{document.number}</strong></td>
                <td>{invoices.data?.find((item) => item.id === document.invoice_id)?.number ?? document.invoice_id.slice(0, 8)}</td>
                <td>{document.items.map((item) => `${productName(item.product_id)} × ${item.quantity}`).join(", ")}</td>
                <td>₹{document.total.toFixed(2)}</td>
                <td><span className={`badge ${statusVariant(document.status)}`}>{document.status}</span></td>
                <td className="row-actions">
                  {canInspect && document.status === "submitted" && <button onClick={() => { setErrorMessage(""); setInspection(document); }}>Inspect</button>}
                  {canApprove && (role === "owner" || document.created_by !== userId) && document.status === "inspected" && <button disabled={approveReturn.isPending} onClick={() => {
                    if (window.confirm(`Approve and post ${document.number}? This updates stock and the ledger.`)) approveReturn.mutate(document.id);
                  }}>Approve &amp; post</button>}
                  {canRefund && kind === "sales" && document.status === "posted" && creditAvailable > 0 &&
                    <button onClick={() => { setErrorMessage(""); setRefund(document); setRefundAmount(creditAvailable.toFixed(2)); }}>Refund ₹{creditAvailable.toFixed(2)}</button>}
                </td>
              </tr>;
            })}</tbody></table></div>}
    </section>
    {creating && <Modal title={`New ${kind} return`} onClose={() => setCreating(false)} wide>
      <form className="workflow-form" onSubmit={submitReturn}>
        <label>Posted source invoice
          <select value={invoiceId} onChange={(event) => { setInvoiceId(event.target.value); setQuantities({}); }} required>
            <option value="">Select invoice</option>
            {eligibleInvoices.map((row) => <option key={row.id} value={row.id}>{row.number} · ₹{row.outstanding}</option>)}
          </select>
        </label>
        {invoice && <div className="table-wrap"><table><thead><tr><th>Product</th><th>Invoiced qty</th><th>Return qty</th><th>Unit price</th></tr></thead>
          <tbody>{invoice.items.map((item) => <tr key={item.id}>
            <td>{productName(item.product_id)}</td><td>{item.quantity}</td>
            <td><input aria-label={`Return quantity ${productName(item.product_id)}`} type="number" min="0" max={item.quantity} step="0.0001" value={quantities[item.id] ?? ""} onChange={(event) => setQuantities((current) => ({ ...current, [item.id]: event.target.value }))} /></td>
            <td>₹{item.unit_price}</td>
          </tr>)}</tbody></table></div>}
        <label>Return reason<textarea required minLength={5} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        <div className="modal-actions"><button type="submit" className="primary" disabled={saveReturn.isPending}>{saveReturn.isPending ? "Submitting..." : "Submit for inspection"}</button></div>
      </form>
    </Modal>}
    {inspection && <Modal title={`Inspect ${inspection.number}`} onClose={() => setInspection(null)} wide>
      <form className="workflow-form" onSubmit={(event) => { event.preventDefault(); inspectReturn.mutate(inspection); }}>
        {inspection.items.map((item) => <div className="panel" key={item.id}>
          <strong>{productName(item.product_id)} · {item.quantity}</strong>
          {kind === "sales" && <label>Disposition
            <select value={item.disposition} onChange={(event) => setInspection((current) => current && ({
              ...current,
              items: current.items.map((line) => line.id === item.id ? { ...line, disposition: event.target.value } : line),
            }))}>
              <option value="resalable">Resalable</option><option value="damaged">Damaged</option><option value="quarantined">Quarantined</option>
            </select>
          </label>}
          <label>Inspection note<textarea value={item.inspection_note ?? ""} onChange={(event) => setInspection((current) => current && ({
            ...current,
            items: current.items.map((line) => line.id === item.id ? { ...line, inspection_note: event.target.value } : line),
          }))} /></label>
        </div>)}
        <div className="modal-actions"><button className="primary" disabled={inspectReturn.isPending}>Save inspection</button></div>
      </form>
    </Modal>}
    {refund && <Modal title={`Refund ${refund.number}`} onClose={() => setRefund(null)}>
      <form className="workflow-form" onSubmit={(event) => { event.preventDefault(); refundReturn.mutate(refund); }}>
        <label>Amount<input type="number" min="0.01" max={refund.total-refund.applied_amount-refund.refunded_amount} step="0.01" required value={refundAmount} onChange={(event) => setRefundAmount(event.target.value)} /></label>
        <label>Method<select value={refundMethod} onChange={(event) => setRefundMethod(event.target.value as "cash" | "bank")}><option value="bank">Bank</option><option value="cash">Cash</option></select></label>
        <div className="modal-actions"><button className="primary" disabled={refundReturn.isPending}>Post refund</button></div>
      </form>
    </Modal>}
  </>;
}
