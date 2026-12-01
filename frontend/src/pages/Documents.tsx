import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api, apiErrorMessage } from "../services/apiClient";
import { queryKeys } from "../config/queryKeys";
import { statusVariant } from "../utils/status";
import DocumentWorkflow, { AllocatePaymentForm, type EditableOrder, type WorkflowKind } from "../components/DocumentWorkflow";
import DocumentDetails from "../components/DocumentDetails";
import Modal from "../components/Modal";

type DocumentKind = "purchase" | "sales" | "goods-receipts" | "purchase-invoices" | "sales-invoices" | "deliveries" | "payments";
type DocumentRow = {
  id: string;
  number: string;
  status?: string;
  total?: number;
  amount?: number;
  allocated_amount?: number;
  outstanding?: number;
  direction?: "receipt" | "payment";
  party_id?: string;
  supplier_id?: string;
  customer_id?: string;
  warehouse_id?: string;
  recipient_name?: string;
  is_reversed?: boolean;
  collections?: Array<{ id: string; number: string; amount: number; status: string }>;
  items?: EditableOrder["items"];
  created_at?: string;
  invoice_date?: string;
};

const config: Record<DocumentKind, { title: string; endpoint: string; queryKey: readonly unknown[]; create: WorkflowKind; createLabel: string }> = {
  purchase: { title: "Purchase", endpoint: "/api/v1/purchase-orders", queryKey: queryKeys.purchaseOrders, create: "purchase", createLabel: "New purchase order" },
  sales: { title: "Sales", endpoint: "/api/v1/sales-orders", queryKey: queryKeys.salesOrders, create: "sales", createLabel: "New sales order" },
  "goods-receipts": { title: "Goods receipts", endpoint: "/api/v1/goods-receipts", queryKey: queryKeys.receipts, create: "goods-receipts", createLabel: "Receive goods" },
  "purchase-invoices": { title: "Supplier invoices", endpoint: "/api/v1/invoices", queryKey: queryKeys.invoices("purchase"), create: "purchase-invoices", createLabel: "Post supplier invoice" },
  "sales-invoices": { title: "Customer invoices", endpoint: "/api/v1/invoices", queryKey: queryKeys.invoices("sales"), create: "sales-invoices", createLabel: "Post customer invoice" },
  deliveries: { title: "Deliveries", endpoint: "/api/v1/deliveries", queryKey: queryKeys.deliveries, create: "deliveries", createLabel: "Create delivery" },
  payments: { title: "Payments", endpoint: "/api/v1/payments", queryKey: queryKeys.payments, create: "payments", createLabel: "Record payment" },
};

function statusLabel(row: DocumentRow, kind: DocumentKind) {
  if (kind !== "payments") return row.status ?? "—";
  const unallocated = Number(row.amount ?? 0) - Number(row.allocated_amount ?? 0);
  return unallocated > 0 ? (Number(row.allocated_amount ?? 0) > 0 ? "Partially allocated" : "Unallocated") : "Allocated";
}

export default function Documents({ kind, role = "owner" }: { kind: DocumentKind; role?: string }) {
  const [creating, setCreating] = useState(false);
  const [editingOrder, setEditingOrder] = useState<EditableOrder | null>(null);
  const [actionError, setActionError] = useState("");
  const [confirmingSales, setConfirmingSales] = useState<DocumentRow | null>(null);
  const [cancellingOrder, setCancellingOrder] = useState<DocumentRow | null>(null);
  const [overrideReason, setOverrideReason] = useState("");
  const [completingDelivery, setCompletingDelivery] = useState<DocumentRow | null>(null);
  const [recipientName, setRecipientName] = useState("");
  const [failingDelivery, setFailingDelivery] = useState<DocumentRow | null>(null);
  const [failureReason, setFailureReason] = useState("");
  const [collecting, setCollecting] = useState<DocumentRow | null>(null);
  const [collectionAmount, setCollectionAmount] = useState("");
  const [collectionMethod, setCollectionMethod] = useState<"cash" | "bank">("cash");
  const [collectionReference, setCollectionReference] = useState("");
  const [collectionRequestKey, setCollectionRequestKey] = useState("");
  const [allocating, setAllocating] = useState<DocumentRow | null>(null);
  const [reversing, setReversing] = useState<DocumentRow | null>(null);
  const [reversalReason, setReversalReason] = useState("");
  const [detailRow, setDetailRow] = useState<DocumentRow | null>(null);
  const queryClient = useQueryClient();
  const canActAs = (...roles: string[]) => role === "owner" || roles.includes(role);
  const canCreate: Record<DocumentKind, boolean> = {
    purchase: canActAs("purchase_manager"),
    sales: canActAs("sales_manager", "salesperson"),
    "goods-receipts": canActAs("purchase_manager", "inventory_manager"),
    "purchase-invoices": canActAs("purchase_manager", "accountant"),
    "sales-invoices": canActAs("sales_manager", "accountant"),
    deliveries: canActAs("sales_manager", "warehouse_staff"),
    payments: canActAs("accountant"),
  };
  const { title, endpoint, queryKey, create, createLabel } = config[kind];
  const params = kind === "purchase-invoices" ? { kind: "purchase" } : kind === "sales-invoices" ? { kind: "sales" } : undefined;
  const { data = [], isLoading, error } = useQuery({
    queryKey,
    queryFn: async () => (params
      ? (await api.get(endpoint, { params })).data
      : (await api.get(endpoint)).data) as DocumentRow[],
  });

  async function runAction(path: string, body?: object) {
    setActionError("");
    try {
      await api.post(path, body ?? {});
      await Promise.all([
        queryClient.invalidateQueries({ queryKey }),
        queryClient.invalidateQueries({ queryKey: queryKeys.dashboard }),
        queryClient.invalidateQueries({ queryKey: queryKeys.inventory }),
        queryClient.invalidateQueries({ queryKey: queryKeys.purchaseOrders }),
        queryClient.invalidateQueries({ queryKey: queryKeys.salesOrders }),
        queryClient.invalidateQueries({ queryKey: queryKeys.receipts }),
        queryClient.invalidateQueries({ queryKey: queryKeys.deliveries }),
        queryClient.invalidateQueries({ queryKey: ["invoices"] }),
      ]);
      return true;
    } catch (error) {
      setActionError(apiErrorMessage(error, "Unable to complete this action. Check the document status, permissions, and required fields."));
      return false;
    }
  }

  function completeDelivery(event: FormEvent) {
    event.preventDefault();
    if (!completingDelivery) return;
    void runAction(`/api/v1/deliveries/${completingDelivery.id}/complete`, { recipient_name: recipientName });
    setCompletingDelivery(null);
    setRecipientName("");
  }

  return (
    <>
      <div className="page-heading">
        <div><p>Operations</p><h1>{title}</h1></div>
        {canCreate[kind] && <button className="primary" onClick={() => setCreating(true)}><Plus size={17} />{createLabel}</button>}
      </div>
      <section className="panel">
        <div className="panel-heading"><div><span>Transaction register</span><h2>{data.length} documents</h2></div></div>
        {actionError && <div className="error-box" role="alert">{actionError}</div>}
        {isLoading ? <div className="loading">Loading...</div> : error ? (
          <div className="error-box" role="alert">Unable to load {title.toLowerCase()}.</div>
        ) : !data.length ? (
          <div className="empty">No {title.toLowerCase()} yet. Create one to start the workflow.</div>
        ) : (
          <div className="table-wrap"><table><thead><tr>
            <th>Number</th><th>Date</th><th>Amount</th><th>Status</th><th>Actions</th>
          </tr></thead><tbody>
            {data.map((row) => <tr key={row.id}>
              <td><strong>{row.number}</strong></td>
              <td>{row.invoice_date ?? row.created_at?.slice(0, 10) ?? "—"}</td>
              <td>₹{row.total ?? row.amount ?? row.outstanding ?? "—"}</td>
              <td><span className={`badge ${statusVariant(String(row.status))}`}>{statusLabel(row, kind)}</span></td>
              <td className="row-actions">
                <button onClick={() => setDetailRow(row)}>Details / Print</button>
                {kind === "purchase" && canActAs("purchase_manager") && row.status === "draft" &&
                  <>
                    <button onClick={() => setEditingOrder({
                      id: row.id, number: row.number, status: row.status ?? "draft",
                      supplier_id: row.supplier_id, warehouse_id: row.warehouse_id ?? "",
                      items: row.items ?? [],
                    })}>Edit</button>
                    <button onClick={() => void runAction(`${endpoint}/${row.id}/approve`)}>Approve</button>
                  </>}
                {kind === "purchase" && canActAs("purchase_manager") && ["draft", "approved"].includes(row.status ?? "")
                  && !(row.items ?? []).some((item) => Number(item.received_qty ?? 0) > 0) &&
                  <button onClick={() => setCancellingOrder(row)}>Cancel</button>}
                {kind === "sales" && canActAs("sales_manager") && row.status === "draft" &&
                  <>
                    <button onClick={() => setEditingOrder({
                      id: row.id, number: row.number, status: row.status ?? "draft",
                      customer_id: row.customer_id, warehouse_id: row.warehouse_id ?? "",
                      items: row.items ?? [],
                    })}>Edit</button>
                    <button onClick={() => { setConfirmingSales(row); setOverrideReason(""); }}>Confirm</button>
                  </>}
                {kind === "sales" && canActAs("sales_manager") && ["draft", "credit_hold", "confirmed", "partial"].includes(row.status ?? "") &&
                  <button onClick={() => setCancellingOrder(row)}>Cancel</button>}
                {kind === "goods-receipts" && canActAs("inventory_manager") && row.status === "draft" &&
                  <button onClick={() => void runAction(`${endpoint}/${row.id}/approve`)}>Approve and receive</button>}
                {kind === "deliveries" && canActAs("warehouse_staff") && row.status === "pending" &&
                  <button onClick={() => void runAction(`${endpoint}/${row.id}/pick`)}>Pick</button>}
                {kind === "deliveries" && canActAs("warehouse_staff") && row.status === "picked" &&
                  <button onClick={() => void runAction(`${endpoint}/${row.id}/pack`)}>Pack</button>}
                {kind === "deliveries" && canActAs("warehouse_staff") && row.status === "packed" &&
                  <button onClick={() => void runAction(`${endpoint}/${row.id}/dispatch`)}>Dispatch</button>}
                {kind === "deliveries" && canActAs("delivery_person", "warehouse_staff") && row.status === "dispatched" &&
                  <>
                    <button onClick={() => { setCompletingDelivery(row); setRecipientName(""); }}>Complete delivery</button>
                    <button onClick={() => { setFailingDelivery(row); setFailureReason(""); }}>Failed delivery</button>
                  </>}
                {kind === "deliveries" && canActAs("warehouse_staff") && row.status === "failed" &&
                  <button onClick={() => void runAction(`${endpoint}/${row.id}/return-to-warehouse`)}>Return to warehouse</button>}
                {kind === "deliveries" && canActAs("delivery_person") && row.status === "delivered" &&
                  <button onClick={() => {
                    setCollecting(row);
                    setCollectionAmount("");
                    setCollectionReference("");
                    setCollectionRequestKey(crypto.randomUUID());
                  }}>Record collection</button>}
                {kind === "deliveries" && canActAs("accountant") && row.collections?.filter((item) => item.status === "recorded").map((collection) =>
                  <button key={collection.id} onClick={() => void runAction(`/api/v1/delivery-collections/${collection.id}/reconcile`)}>
                    Reconcile ₹{collection.amount}
                  </button>)}
                {kind === "payments" && canActAs("accountant") && Number(row.amount ?? 0) > Number(row.allocated_amount ?? 0) &&
                  <button onClick={() => setAllocating(row)}>Allocate</button>}
                {kind === "payments" && canActAs("accountant") && !row.is_reversed &&
                  <button onClick={() => { setReversalReason(""); setReversing(row); }}>Reverse</button>}
                {!["purchase", "sales", "goods-receipts", "deliveries", "payments"].includes(kind) && <span>Posted</span>}
              </td>
            </tr>)}
          </tbody></table></div>
        )}
      </section>

      {(creating || editingOrder) && <DocumentWorkflow kind={create} initialOrder={editingOrder ?? undefined} onClose={() => { setCreating(false); setEditingOrder(null); }} onSaved={() => {
        setCreating(false);
        setEditingOrder(null);
        void queryClient.invalidateQueries({ queryKey });
        void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
      }} />}
      {cancellingOrder && <Modal title={`Cancel ${cancellingOrder.number}?`} onClose={() => setCancellingOrder(null)}>
        <p>{kind === "sales" ? "Any undispatched stock reservation will be released." : "This purchase order can only be cancelled before goods are received."}</p>
        <div className="modal-actions">
          <button type="button" onClick={() => setCancellingOrder(null)}>Keep order</button>
          <button type="button" className="primary" onClick={() => {
            void runAction(`${endpoint}/${cancellingOrder.id}/cancel`);
            setCancellingOrder(null);
          }}>Cancel order</button>
        </div>
      </Modal>}
      {confirmingSales && <Modal title={`Confirm ${confirmingSales.number}`} onClose={() => setConfirmingSales(null)}>
        <form className="workflow-form" onSubmit={(event) => {
          event.preventDefault();
          void runAction(`/api/v1/sales-orders/${confirmingSales.id}/confirm`, { override_reason: overrideReason || null });
          setConfirmingSales(null);
        }}>
          <p>Confirmation validates stock and customer credit. Enter a reason only when authorizing a credit override.</p>
          <label>Credit override reason (optional)<input value={overrideReason} onChange={(event) => setOverrideReason(event.target.value)} /></label>
          <div className="modal-actions"><button type="submit" className="primary">Confirm order</button></div>
        </form>
      </Modal>}
      {completingDelivery && <Modal title={`Complete ${completingDelivery.number}`} onClose={() => setCompletingDelivery(null)}>
        <form className="workflow-form" onSubmit={completeDelivery}>
          <label>Received by<input required minLength={2} value={recipientName} onChange={(event) => setRecipientName(event.target.value)} /></label>
          <div className="modal-actions"><button className="primary">Mark delivered</button></div>
        </form>
      </Modal>}
      {failingDelivery && <Modal title={`Mark ${failingDelivery.number} as failed`} onClose={() => setFailingDelivery(null)}>
        <form className="workflow-form" onSubmit={(event) => {
          event.preventDefault();
          void runAction(`/api/v1/deliveries/${failingDelivery.id}/fail`, { reason: failureReason });
          setFailingDelivery(null);
        }}>
          <label>Failure reason<input required minLength={5} maxLength={500} value={failureReason} onChange={(event) => setFailureReason(event.target.value)} /></label>
          <div className="modal-actions"><button className="primary">Record failed delivery</button></div>
        </form>
      </Modal>}
      {collecting && <Modal title={`Record collection for ${collecting.number}`} onClose={() => setCollecting(null)}>
        <form className="workflow-form" onSubmit={async (event) => {
          event.preventDefault();
          const saved = await runAction(`/api/v1/deliveries/${collecting.id}/collections`, {
            idempotency_key: collectionRequestKey,
            amount: Number(collectionAmount), method: collectionMethod, reference: collectionReference || null,
          });
          if (saved) setCollecting(null);
        }}>
          <label>Amount (₹)<input required type="number" min="0.01" step="0.01" value={collectionAmount} onChange={(event) => setCollectionAmount(event.target.value)} /></label>
          <label>Method<select value={collectionMethod} onChange={(event) => setCollectionMethod(event.target.value as "cash" | "bank")}><option value="cash">Cash</option><option value="bank">Bank</option></select></label>
          <label>Reference<input maxLength={100} value={collectionReference} onChange={(event) => setCollectionReference(event.target.value)} /></label>
          <div className="modal-actions"><button className="primary">Record collection</button></div>
        </form>
      </Modal>}
      {allocating && <AllocatePaymentForm
        payment={{
          id: allocating.id,
          direction: allocating.direction ?? "receipt",
          party_id: allocating.party_id ?? "",
          amount: Number(allocating.amount ?? 0),
          allocated_amount: Number(allocating.allocated_amount ?? 0),
        }}
        onClose={() => setAllocating(null)}
        onSaved={() => { setAllocating(null); void queryClient.invalidateQueries({ queryKey }); }}
      />}
      {reversing && <Modal title={`Reverse ${reversing.number}?`} onClose={() => setReversing(null)}>
        <form className="workflow-form" onSubmit={async (event) => {
          event.preventDefault();
          const reversed = await runAction(`/api/v1/payments/${reversing.id}/reverse`, { reason: reversalReason });
          if (reversed) setReversing(null);
        }}>
          <p>This creates a balanced reversing journal and restores allocated invoice balances. It cannot be undone.</p>
          <label>Reason<input required minLength={5} maxLength={500} value={reversalReason} onChange={(event) => setReversalReason(event.target.value)} /></label>
          <div className="modal-actions"><button type="submit" className="primary">Post reversal</button></div>
        </form>
      </Modal>}
      {detailRow && <DocumentDetails kind={kind} id={detailRow.id} onClose={() => setDetailRow(null)} />}
    </>
  );
}
