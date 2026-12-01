import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Modal from "../components/Modal";
import { api, apiErrorMessage } from "../services/apiClient";
import { queryKeys } from "../config/queryKeys";
import type { Product, Warehouse } from "../types";

type Tab = "transfers" | "adjustments" | "counts";
type TransferItem = { id: string; product_id: string; quantity: number; received_qty: number };
type Transfer = { id: string; number: string; status: string; from_warehouse_id: string; to_warehouse_id: string; items: TransferItem[] };
type Adjustment = { id: string; number: string; status: string; warehouse_id: string; reason: string; created_by: string; items: Array<{ product_id: string; quantity_delta: number; blocked_delta: number; disposition: string }> };
type StockCount = { id: string; number: string; status: string; warehouse_id: string; items: Array<{ id: string; product_id: string; snapshot_qty: number; counted_qty: number }> };
type ReorderSuggestion = { sku: string; product: string; warehouse: string; available: number; reorder_point: number; suggested_quantity: number };

export default function StockOperations({ role = "owner", userId }: { role?: string; userId?: string }) {
  const [tab, setTab] = useState<Tab>("transfers");
  const [errorMessage, setErrorMessage] = useState("");
  const [receivingTransfer, setReceivingTransfer] = useState<Transfer | null>(null);
  const [lineIds, setLineIds] = useState([0]);
  const nextLineId = useRef(1);
  const activeTab = useRef(tab);
  const formRef = useRef<HTMLFormElement>(null);
  const queryClient = useQueryClient();
  const canApprove = role === "owner" || role === "inventory_manager";
  const warehouses = useQuery({ queryKey: queryKeys.warehouses, queryFn: async () => (await api.get("/api/v1/warehouses")).data as Warehouse[] });
  const products = useQuery({ queryKey: queryKeys.products, queryFn: async () => (await api.get("/api/v1/products", { params: { size: 100 } })).data.items as Product[] });
  const transfers = useQuery({ queryKey: ["stock-transfers"], queryFn: async () => (await api.get("/api/v1/inventory/transfers")).data as Transfer[] });
  const adjustments = useQuery({ queryKey: ["stock-adjustments"], queryFn: async () => (await api.get("/api/v1/inventory/adjustments")).data as Adjustment[] });
  const counts = useQuery({ queryKey: ["stock-counts"], queryFn: async () => (await api.get("/api/v1/inventory/counts")).data as StockCount[] });
  const reorder = useQuery({ queryKey: ["reorder-suggestions"], queryFn: async () => (await api.get("/api/v1/inventory/reorder-suggestions")).data as ReorderSuggestion[] });
  const resetLines = () => setLineIds([nextLineId.current++]);
  const addLine = () => setLineIds((current) => [...current, nextLineId.current++]);
  const removeLine = (id: number) => setLineIds((current) => current.length > 1 ? current.filter((lineId) => lineId !== id) : current);
  const mutation = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: object; tab: Tab; closeReceive?: boolean }) => api.post(path, body),
    onSuccess: async (_result, variables) => {
      setErrorMessage("");
      if (variables.closeReceive) setReceivingTransfer(null);
      if (activeTab.current === variables.tab) {
        formRef.current?.reset();
        resetLines();
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["stock-transfers"] }),
        queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] }),
        queryClient.invalidateQueries({ queryKey: ["stock-counts"] }),
        queryClient.invalidateQueries({ queryKey: ["reorder-suggestions"] }),
        queryClient.invalidateQueries({ queryKey: queryKeys.inventory }),
        queryClient.invalidateQueries({ queryKey: queryKeys.dashboard }),
      ]);
    },
    onError: (error) => setErrorMessage(apiErrorMessage(error, "Unable to complete the stock operation.")),
  });
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const productIds = form.getAll("product_id").map(String);
    if (new Set(productIds).size !== productIds.length) {
      setErrorMessage("Each product may appear only once in an operation.");
      return;
    }
    if (tab === "transfers") {
      const quantities = form.getAll("quantity").map(Number);
      mutation.mutate({ path: "/api/v1/inventory/transfers", tab, body: {
        from_warehouse_id: String(form.get("from_warehouse_id")),
        to_warehouse_id: String(form.get("to_warehouse_id")),
        items: productIds.map((product_id, index) => ({ product_id, quantity: quantities[index] })),
      } });
    } else if (tab === "adjustments") {
      const quantityDeltas = form.getAll("quantity_delta").map((value) => Number(value || 0));
      const blockedDeltas = form.getAll("blocked_delta").map((value) => Number(value || 0));
      if (quantityDeltas.every((quantity, index) => quantity === 0 && blockedDeltas[index] === 0)) {
        setErrorMessage("Enter a non-zero physical or blocked quantity change.");
        return;
      }
      if (quantityDeltas.some((quantity, index) => quantity === 0 && blockedDeltas[index] === 0)) {
        setErrorMessage("Each product line needs a non-zero physical or blocked quantity change.");
        return;
      }
      const dispositions = form.getAll("disposition").map(String);
      const lineReasons = form.getAll("line_reason").map(String);
      mutation.mutate({ path: "/api/v1/inventory/adjustments", tab, body: {
        warehouse_id: String(form.get("warehouse_id")),
        reason: String(form.get("reason")),
        items: productIds.map((product_id, index) => ({
          product_id,
          quantity_delta: quantityDeltas[index],
          blocked_delta: blockedDeltas[index],
          disposition: dispositions[index],
          reason: lineReasons[index] || null,
        })),
      } });
    } else {
      const countedQuantities = form.getAll("counted_qty").map(Number);
      mutation.mutate({ path: "/api/v1/inventory/counts", tab, body: {
        warehouse_id: String(form.get("warehouse_id")),
        reason: String(form.get("reason")),
        items: productIds.map((product_id, index) => ({ product_id, counted_qty: countedQuantities[index] })),
      } });
    }
  }
  const productLine = (lineId: number, index: number) => <fieldset className="stock-operation-line" key={lineId}>
    <legend>Product {index + 1}</legend>
    <label>Product<select name="product_id" required defaultValue=""><option value="" disabled>Select product</option>{products.data?.map((row) => <option key={row.id} value={row.id}>{row.sku} · {row.name}</option>)}</select></label>
    {tab === "transfers" && <label>Quantity<input name="quantity" type="number" min="0.0001" step="0.0001" required /></label>}
    {tab === "adjustments" && <>
      <label>Physical quantity change<input name="quantity_delta" type="number" step="0.0001" /></label>
      <label>Blocked quantity change<input name="blocked_delta" type="number" step="0.0001" /></label>
      <label>Disposition<select name="disposition" defaultValue="resalable"><option value="resalable">Resalable / unblocked</option><option value="damaged">Damaged</option><option value="quarantined">Quarantined</option></select></label>
      <label>Line detail (optional)<input name="line_reason" maxLength={500} /></label>
    </>}
    {tab === "counts" && <label>Counted physical quantity<input name="counted_qty" type="number" min="0" step="0.0001" required /></label>}
    {lineIds.length > 1 && <button type="button" className="remove-stock-line" aria-label={`Remove product ${index + 1}`} onClick={() => removeLine(lineId)}>Remove line</button>}
  </fieldset>;
  const warehouseName = (id: string) => warehouses.data?.find((item) => item.id === id)?.name ?? "Unknown warehouse";
  const productName = (id: string) => products.data?.find((item) => item.id === id)?.name ?? id.slice(0, 8);
  const action = (path: string, label: string) => <button disabled={mutation.isPending} onClick={() => {
    setErrorMessage("");
    mutation.mutate({ path, body: {}, tab });
  }}>{label}</button>;
  function submitReceipt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!receivingTransfer) return;
    const form = new FormData(event.currentTarget);
    const items = receivingTransfer.items.flatMap((item) => {
      const rawQuantity = String(form.get(item.id) ?? "").trim();
      return rawQuantity ? [{ transfer_item_id: item.id, quantity: Number(rawQuantity) }] : [];
    });
    if (!items.length) {
      setErrorMessage("Enter a quantity for at least one transfer line.");
      return;
    }
    if (items.some((item) => !Number.isFinite(item.quantity) || item.quantity <= 0)) {
      setErrorMessage("Receipt quantities must be positive valid numbers.");
      return;
    }
    setErrorMessage("");
    mutation.mutate({
      path: `/api/v1/inventory/transfers/${receivingTransfer.id}/receive`,
      body: { items },
      tab: "transfers",
      closeReceive: true,
    });
  }

  return <>
    <div className="page-heading"><div><p>Stock control</p><h1>Inventory operations</h1></div></div>
    <section className="panel">
      <div className="panel-heading"><div><span>Suggested replenishment</span><h2>{reorder.data?.length ?? 0} low-stock lines</h2></div></div>
      {reorder.isLoading ? <div className="loading">Calculating reorder suggestions...</div>
        : reorder.error ? <div className="error-box" role="alert">Unable to load reorder suggestions.</div>
        : !reorder.data?.length ? <div className="empty">No products currently need replenishment.</div>
        : <div className="table-wrap"><table><thead><tr><th>SKU</th><th>Product</th><th>Warehouse</th><th>Available</th><th>Reorder point</th><th>Suggested quantity</th></tr></thead>
          <tbody>{reorder.data.map((row) => <tr key={`${row.sku}-${row.warehouse}`}><td>{row.sku}</td><td>{row.product}</td><td>{row.warehouse}</td><td>{row.available}</td><td>{row.reorder_point}</td><td>{row.suggested_quantity}</td></tr>)}</tbody></table></div>}
    </section>
    <div className="panel-heading stock-tabs" role="tablist" aria-label="Inventory operations">
      {(["transfers","adjustments","counts"] as const).map((value) => <button key={value} role="tab" aria-selected={tab===value} className={tab===value?"primary":""} onClick={() => { activeTab.current = value; formRef.current?.reset(); setTab(value); setErrorMessage(""); resetLines(); }}>
        {value === "transfers" ? "Warehouse transfers" : value === "adjustments" ? "Stock adjustments" : "Physical counts"}
      </button>)}
    </div>
    {errorMessage && <div className="error-box" role="alert">{errorMessage}</div>}
    <form key={tab} ref={formRef} className="workflow-form panel stock-operation-form" onSubmit={onSubmit}>
      {tab === "transfers" ? <>
        <div className="form-section-heading"><span>New movement</span><h2>Create a warehouse transfer</h2><p>Move stock between warehouses with an auditable in-transit record.</p></div>
        <label>From warehouse<select name="from_warehouse_id" required defaultValue=""><option value="" disabled>Select source</option>{warehouses.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>To warehouse<select name="to_warehouse_id" required defaultValue=""><option value="" disabled>Select destination</option>{warehouses.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <div className="stock-operation-lines"><div className="line-items-heading"><strong>Products</strong><button type="button" onClick={addLine}>Add product line</button></div>{lineIds.map(productLine)}</div>
      </> : tab === "adjustments" ? <>
        <div className="form-section-heading"><span>Controlled correction</span><h2>Submit a stock adjustment</h2><p>Every adjustment requires a reason and approval before posting.</p></div>
        <label>Warehouse<select name="warehouse_id" required>{warehouses.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>Reason<input name="reason" minLength={5} maxLength={500} required /></label>
        <div className="stock-operation-lines"><div className="line-items-heading"><strong>Products</strong><button type="button" onClick={addLine}>Add product line</button></div>{lineIds.map(productLine)}</div>
      </> : <>
        <div className="form-section-heading"><span>Reconciliation</span><h2>Start a physical stock count</h2><p>Capture the observed quantity and reconcile it against the system snapshot.</p></div>
        <label>Warehouse<select name="warehouse_id" required>{warehouses.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>Count reason<input name="reason" minLength={5} maxLength={500} required /></label>
        <div className="stock-operation-lines"><div className="line-items-heading"><strong>Products</strong><button type="button" onClick={addLine}>Add product line</button></div>{lineIds.map(productLine)}</div>
      </>}
      <button className="primary" disabled={mutation.isPending || !warehouses.data?.length || !products.data?.length}>{mutation.isPending ? "Saving..." : tab==="transfers" ? "Create transfer" : tab==="adjustments" ? "Submit for approval" : "Create count"}</button>
    </form>
    {tab==="transfers" && <section className="panel"><div className="panel-heading"><div><span>Movement register</span><h2>Warehouse transfers</h2></div></div>{transfers.isLoading ? <div className="loading">Loading transfers...</div> : transfers.error ? <div className="error-box" role="alert">Unable to load transfers.</div> : !transfers.data?.length ? <div className="empty">No transfers yet. Create one when stock needs to move between warehouses.</div> : <div className="table-wrap"><table><thead><tr><th>Transfer</th><th>From</th><th>To</th><th>Items received / planned</th><th>Status</th><th>Action</th></tr></thead><tbody>{transfers.data.map((row) => <tr key={row.id}><td>{row.number}</td><td>{warehouseName(row.from_warehouse_id)}</td><td>{warehouseName(row.to_warehouse_id)}</td><td>{row.items.map((item) => `${productName(item.product_id)} × ${item.received_qty}/${item.quantity}`).join(", ")}</td><td><span className="badge">{row.status.replaceAll("_", " ")}</span></td><td>{row.status==="draft"&&canApprove?action(`/api/v1/inventory/transfers/${row.id}/dispatch`,"Dispatch"):["in_transit","partially_received"].includes(row.status)?<button disabled={mutation.isPending} onClick={() => { setErrorMessage(""); setReceivingTransfer(row); }}>Receive</button>: "—"}</td></tr>)}</tbody></table></div>}</section>}
    {tab==="adjustments" && <section className="panel"><div className="panel-heading"><div><span>Approval register</span><h2>Stock adjustments</h2></div></div>{adjustments.isLoading ? <div className="loading">Loading adjustments...</div> : adjustments.error ? <div className="error-box" role="alert">Unable to load adjustments.</div> : !adjustments.data?.length ? <div className="empty">No adjustments are awaiting action.</div> : <div className="table-wrap"><table><thead><tr><th>Adjustment</th><th>Warehouse</th><th>Reason</th><th>Changes</th><th>Status</th><th>Action</th></tr></thead><tbody>{adjustments.data.map((row) => <tr key={row.id}><td>{row.number}</td><td>{warehouseName(row.warehouse_id)}</td><td>{row.reason}</td><td>{row.items.map((item) => `${productName(item.product_id)}: ${item.quantity_delta} physical, ${item.blocked_delta} blocked`).join("; ")}</td><td><span className="badge">{row.status}</span></td><td>{row.status==="submitted"&&canApprove&&(role==="owner"||row.created_by!==userId)?action(`/api/v1/inventory/adjustments/${row.id}/approve`,"Approve"): "—"}</td></tr>)}</tbody></table></div>}</section>}
    {tab==="counts" && <section className="panel"><div className="panel-heading"><div><span>Reconciliation register</span><h2>Physical counts</h2></div></div>{counts.isLoading ? <div className="loading">Loading counts...</div> : counts.error ? <div className="error-box" role="alert">Unable to load counts.</div> : !counts.data?.length ? <div className="empty">No physical counts have been started.</div> : <div className="table-wrap"><table><thead><tr><th>Count</th><th>Warehouse</th><th>Product</th><th>Snapshot</th><th>Counted</th><th>Status</th><th>Action</th></tr></thead><tbody>{counts.data.flatMap((row) => row.items.map((item) => <tr key={`${row.id}-${item.id}`}><td>{row.number}</td><td>{warehouseName(row.warehouse_id)}</td><td>{productName(item.product_id)}</td><td>{item.snapshot_qty}</td><td>{item.counted_qty}</td><td><span className="badge">{row.status}</span></td><td>{row.status==="counting"&&canApprove?action(`/api/v1/inventory/counts/${row.id}/reconcile`,"Reconcile"): "—"}</td></tr>))}</tbody></table></div>}</section>}
    {receivingTransfer && <Modal title={`Receive ${receivingTransfer.number}`} onClose={() => setReceivingTransfer(null)}>
      <form className="workflow-form" onSubmit={submitReceipt}>
        <p>Enter the quantities received now. Leave remaining products blank to receive them later.</p>
        {receivingTransfer.items.filter((item) => item.quantity > item.received_qty).map((item) => {
          const remaining = item.quantity - item.received_qty;
          return <label key={item.id}>{productName(item.product_id)} · remaining {remaining}
            <input aria-label={`Receive ${productName(item.product_id)}`} name={item.id} type="number" min="0.0001" max={remaining} step="0.0001" />
          </label>;
        })}
        {errorMessage && <div className="form-error" role="alert">{errorMessage}</div>}
        <div className="modal-actions"><button type="submit" className="primary" disabled={mutation.isPending}>{mutation.isPending ? "Receiving..." : "Post receipt"}</button></div>
      </form>
    </Modal>}
  </>;
}
