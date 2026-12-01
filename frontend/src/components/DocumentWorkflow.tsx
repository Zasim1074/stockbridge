import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";
import type { Invoice, Party, Product, Warehouse } from "../types";
import { queryKeys } from "../config/queryKeys";
import LineItemsEditor, { type OrderLine } from "./LineItemsEditor";
import Modal from "./Modal";
import PaymentAllocationTable, { type AllocationRow } from "./PaymentAllocationTable";
import SearchableSelect from "./SearchableSelect";

export type WorkflowKind = "purchase" | "sales" | "goods-receipts" | "purchase-invoices" | "sales-invoices" | "deliveries" | "payments";

const titles: Record<WorkflowKind, string> = {
  purchase: "Create purchase order",
  sales: "Create sales order",
  "goods-receipts": "Create goods receipt",
  "purchase-invoices": "Post supplier invoice",
  "sales-invoices": "Post customer invoice",
  deliveries: "Create delivery",
  payments: "Record payment",
};

function WorkflowError({ error }: { error: unknown }) {
  return error ? <div className="form-error" role="alert">{apiErrorMessage(error, "Unable to save. Review the selected records and amounts, then try again.")}</div> : null;
}

export type EditableOrder = {
  id: string;
  number: string;
  status: string;
  supplier_id?: string;
  customer_id?: string;
  warehouse_id: string;
  items: Array<{ id: string; product_id: string; quantity: number; unit_price?: number; tax_rate?: number; received_qty?: number; dispatched_qty?: number }>;
};

function OrderForm({ kind, initialOrder, onSaved }: { kind: "purchase" | "sales"; initialOrder?: EditableOrder; onSaved: () => void }) {
  const [partyId, setPartyId] = useState(initialOrder?.supplier_id ?? initialOrder?.customer_id ?? "");
  const [warehouseId, setWarehouseId] = useState(initialOrder?.warehouse_id ?? "");
  const [lines, setLines] = useState<OrderLine[]>(initialOrder?.items.map((line) => ({
    product_id: line.product_id,
    quantity: Number(line.quantity),
    unit_price: Number(line.unit_price ?? 0),
    tax_rate: Number(line.tax_rate ?? 0),
  })) ?? []);
  const [validation, setValidation] = useState("");
  const queryClient = useQueryClient();
  const parties = useQuery({ queryKey: queryKeys.parties, queryFn: async () => (await api.get("/api/v1/parties", { params: { size: 100 } })).data.items as Party[] });
  const products = useQuery({ queryKey: queryKeys.products, queryFn: async () => (await api.get("/api/v1/products", { params: { size: 100 } })).data.items as Product[] });
  const warehouses = useQuery({ queryKey: queryKeys.warehouses, queryFn: async () => (await api.get("/api/v1/warehouses")).data as Warehouse[] });
  const save = useMutation({
    mutationFn: (body: object) => {
      const path = kind === "purchase" ? "/api/v1/purchase-orders" : "/api/v1/sales-orders";
      return initialOrder ? api.put(`${path}/${initialOrder.id}`, body) : api.post(path, body);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: kind === "purchase" ? queryKeys.purchaseOrders : queryKeys.salesOrders });
      onSaved();
    },
  });
  const partyKind = kind === "purchase" ? "supplier" : "customer";
  const eligibleParties = (parties.data ?? []).filter((party) => party.kind === partyKind || party.kind === "both");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!partyId || !warehouseId || !lines.length || lines.some((line) =>
      !line.product_id || !Number.isFinite(line.quantity) || line.quantity <= 0
      || !Number.isFinite(line.unit_price) || line.unit_price < 0
      || !Number.isFinite(line.tax_rate) || line.tax_rate < 0)) {
      setValidation("Choose a party and warehouse, and add valid product lines.");
      return;
    }
    setValidation("");
    save.mutate({ party_id: partyId, warehouse_id: warehouseId, items: lines });
  }
  if (parties.isLoading || products.isLoading || warehouses.isLoading) return <div className="loading">Loading order options...</div>;
  if (parties.error || products.error || warehouses.error) return <div className="error-box" role="alert">Unable to load order options.</div>;
  return <form className="workflow-form" onSubmit={submit}>
    <SearchableSelect label={kind === "purchase" ? "Supplier" : "Customer"} options={eligibleParties.map((party) => ({ value: party.id, label: `${party.code} · ${party.name}` }))} value={partyId} onChange={setPartyId} />
    <SearchableSelect label="Warehouse" options={(warehouses.data ?? []).map((warehouse) => ({ value: warehouse.id, label: `${warehouse.code} · ${warehouse.name}` }))} value={warehouseId} onChange={setWarehouseId} />
    <LineItemsEditor products={products.data ?? []} lines={lines} onChange={setLines} priceMode={kind} />
    {validation && <div className="form-error" role="alert">{validation}</div>}
    <WorkflowError error={save.error} />
    <div className="modal-actions"><button type="submit" className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : initialOrder ? "Save changes" : "Save draft"}</button></div>
  </form>;
}

type OrderSource = EditableOrder;

function GoodsReceiptForm({ onSaved }: { onSaved: () => void }) {
  const [purchaseOrderId, setPurchaseOrderId] = useState("");
  const [quantities, setQuantities] = useState<Record<string, { accepted_qty: number; rejected_qty: number }>>({});
  const [validation, setValidation] = useState("");
  const queryClient = useQueryClient();
  const orders = useQuery({ queryKey: queryKeys.purchaseOrders, queryFn: async () => (await api.get("/api/v1/purchase-orders")).data as OrderSource[] });
  const eligible = (orders.data ?? []).filter((order) => ["approved", "partial"].includes(order.status));
  const order = eligible.find((item) => item.id === purchaseOrderId);
  useEffect(() => {
    const remaining = Object.fromEntries((order?.items ?? []).map((line) => {
      const quantity = Number(line.quantity) - Number(line.received_qty ?? 0);
      return [line.id, { accepted_qty: quantity, rejected_qty: 0 }];
    }));
    setQuantities(remaining);
  }, [purchaseOrderId]);
  const save = useMutation({
    mutationFn: () => api.post("/api/v1/goods-receipts", {
      purchase_order_id: purchaseOrderId,
      items: order?.items.map((line) => ({
        purchase_order_item_id: line.id,
        ...quantities[line.id],
      })).filter((line) => line.accepted_qty > 0),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.receipts });
      await queryClient.invalidateQueries({ queryKey: queryKeys.purchaseOrders });
      onSaved();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!order || order.items.some((line) => (quantities[line.id]?.rejected_qty ?? 0) > 0 && (quantities[line.id]?.accepted_qty ?? 0) <= 0)) {
      setValidation("A rejected quantity must be recorded with a positive accepted quantity on the same line.");
      return;
    }
    if (!order.items.some((line) => (quantities[line.id]?.accepted_qty ?? 0) > 0)) {
      setValidation("Select a receivable order and enter at least one accepted quantity.");
      return;
    }
    setValidation("");
    save.mutate();
  }
  if (orders.isLoading) return <div className="loading">Loading purchase orders...</div>;
  if (orders.error) return <div className="error-box" role="alert">Unable to load purchase orders.</div>;
  return <form className="workflow-form" onSubmit={submit}>
    <SearchableSelect label="Approved purchase order" options={eligible.map((item) => ({ value: item.id, label: `${item.number} · ${item.status}` }))} value={purchaseOrderId} onChange={setPurchaseOrderId} />
    {order?.items.map((line, index) => <div className="receipt-line" key={line.id}>
      <strong>Line {index + 1} · remaining {Number(line.quantity) - Number(line.received_qty ?? 0)}</strong>
      <label>Accepted<input aria-label={`Accepted quantity ${index + 1}`} type="number" min="0" step="any"
        value={quantities[line.id]?.accepted_qty ?? 0}
        onChange={(event) => setQuantities({ ...quantities, [line.id]: { ...quantities[line.id], accepted_qty: Number(event.target.value) } })} /></label>
      <label>Rejected<input aria-label={`Rejected quantity ${index + 1}`} type="number" min="0" step="any"
        value={quantities[line.id]?.rejected_qty ?? 0}
        onChange={(event) => setQuantities({ ...quantities, [line.id]: { ...quantities[line.id], rejected_qty: Number(event.target.value) } })} /></label>
    </div>)}
    {validation && <div className="form-error" role="alert">{validation}</div>}
    <WorkflowError error={save.error} />
    <div className="modal-actions"><button className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : "Create receipt"}</button></div>
  </form>;
}

function InvoiceForm({ kind, onSaved }: { kind: "purchase-invoices" | "sales-invoices"; onSaved: () => void }) {
  const purchase = kind === "purchase-invoices";
  const [sourceId, setSourceId] = useState("");
  const [invoiceDate, setInvoiceDate] = useState(new Date().toISOString().slice(0, 10));
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const queryClient = useQueryClient();
  const sourceKey = purchase ? queryKeys.purchaseOrders : queryKeys.salesOrders;
  const orders = useQuery({
    queryKey: sourceKey,
    queryFn: async () => (await api.get(purchase ? "/api/v1/purchase-orders" : "/api/v1/sales-orders")).data as OrderSource[],
  });
  const invoiceQueryKey = queryKeys.invoices(purchase ? "purchase" : "sales");
  const invoices = useQuery({
    queryKey: invoiceQueryKey,
    queryFn: async () => (await api.get("/api/v1/invoices", { params: { kind: purchase ? "purchase" : "sales" } })).data as Invoice[],
  });
  const receipts = useQuery({
    queryKey: queryKeys.receipts,
    queryFn: async () => (await api.get("/api/v1/goods-receipts")).data as Array<{
      purchase_order_id: string; status: string;
      items: Array<{ purchase_order_item_id: string; accepted_qty: number }>;
    }>,
    enabled: purchase,
  });
  const eligible = (orders.data ?? []).filter((order) => purchase
    ? ["partial", "complete"].includes(order.status)
    : ["confirmed", "partial", "complete"].includes(order.status));
  const order = eligible.find((item) => item.id === sourceId);
  const invoiceableLines = (order?.items ?? []).map((line) => {
    const sourceField = purchase ? "purchase_order_item_id" : "sales_order_item_id";
    const alreadyInvoiced = (invoices.data ?? [])
      .filter((invoice) => invoice.source_id === order?.id)
      .flatMap((invoice) => invoice.items ?? [])
      .filter((invoiceLine) => invoiceLine[sourceField] === line.id)
      .reduce((sum, invoiceLine) => sum + Number(invoiceLine.quantity), 0);
    const accepted = purchase
      ? (receipts.data ?? [])
        .filter((receipt) => receipt.purchase_order_id === order?.id && receipt.status === "posted")
        .flatMap((receipt) => receipt.items)
        .filter((receiptLine) => receiptLine.purchase_order_item_id === line.id)
        .reduce((sum, receiptLine) => sum + Number(receiptLine.accepted_qty), 0)
      : Number(line.quantity);
    return { ...line, remaining: Math.max(0, Math.min(Number(line.quantity), accepted) - alreadyInvoiced) };
  }).filter((line) => line.remaining > 0);
  useEffect(() => {
    setQuantities(Object.fromEntries(invoiceableLines.map((line) => [line.id, line.remaining])));
  }, [sourceId, invoices.data, receipts.data, orders.data]);
  const save = useMutation({
    mutationFn: () => api.post(purchase ? "/api/v1/invoices/purchase" : "/api/v1/invoices/sales", {
      source_id: sourceId,
      invoice_date: invoiceDate,
      items: invoiceableLines.filter((line) => (quantities[line.id] ?? 0) > 0)
        .map((line) => ({ source_item_id: line.id, quantity: quantities[line.id] })),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.invoices(purchase ? "purchase" : "sales") });
      onSaved();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (sourceId) save.mutate();
  }
  if (orders.isLoading || invoices.isLoading || (purchase && receipts.isLoading)) return <div className="loading">Loading orders...</div>;
  if (orders.error || invoices.error || (purchase && receipts.error)) return <div className="error-box" role="alert">Unable to load orders and invoice history.</div>;
  return <form className="workflow-form" onSubmit={submit}>
    <SearchableSelect label={purchase ? "Received purchase order" : "Confirmed sales order"} options={eligible.map((order) => ({ value: order.id, label: `${order.number} · ${order.status}` }))} value={sourceId} onChange={(value) => { setSourceId(value); setQuantities({}); }} />
    <label>Invoice date<input type="date" required value={invoiceDate} onChange={(event) => setInvoiceDate(event.target.value)} /></label>
    {order && invoiceableLines.map((line, index) => <label key={line.id}>
      Line {index + 1} · quantity available to invoice {line.remaining}
      <input aria-label={`Invoice quantity ${index + 1}`} type="number" min="0" max={line.remaining} step="any"
        value={quantities[line.id] ?? 0}
        onChange={(event) => setQuantities({ ...quantities, [line.id]: Number(event.target.value) })} />
      <span className="form-hint">Unit price ₹{line.unit_price} · tax {line.tax_rate}%</span>
    </label>)}
    <p className="form-hint">Invoice quantities are limited to unbilled sales quantities or accepted purchase receipts. Remaining quantities can be invoiced later.</p>
    <WorkflowError error={save.error} />
    <div className="modal-actions"><button className="primary" disabled={!sourceId || !invoiceableLines.some((line) => (quantities[line.id] ?? 0) > 0) || save.isPending}>{save.isPending ? "Posting..." : "Post invoice"}</button></div>
  </form>;
}

function DeliveryForm({ onSaved }: { onSaved: () => void }) {
  const [salesOrderId, setSalesOrderId] = useState("");
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [validation, setValidation] = useState("");
  const queryClient = useQueryClient();
  const orders = useQuery({ queryKey: queryKeys.salesOrders, queryFn: async () => (await api.get("/api/v1/sales-orders")).data as OrderSource[] });
  const eligible = (orders.data ?? []).filter((order) => ["confirmed", "partial"].includes(order.status));
  const order = eligible.find((item) => item.id === salesOrderId);
  useEffect(() => {
    setQuantities(Object.fromEntries((order?.items ?? []).map((line) =>
      [line.id, Number(line.quantity) - Number(line.dispatched_qty ?? 0)])));
  }, [salesOrderId]);
  const save = useMutation({
    mutationFn: () => api.post("/api/v1/deliveries", {
      sales_order_id: salesOrderId,
      items: order?.items.map((line) => ({ sales_order_item_id: line.id, quantity: quantities[line.id] ?? 0 })).filter((line) => line.quantity > 0),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.deliveries });
      onSaved();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!order || !Object.values(quantities).some((quantity) => quantity > 0)) {
      setValidation("Choose a sales order and enter at least one quantity to dispatch.");
      return;
    }
    setValidation("");
    save.mutate();
  }
  if (orders.isLoading) return <div className="loading">Loading sales orders...</div>;
  if (orders.error) return <div className="error-box" role="alert">Unable to load sales orders.</div>;
  return <form className="workflow-form" onSubmit={submit}>
    <SearchableSelect label="Confirmed sales order" options={eligible.map((item) => ({ value: item.id, label: `${item.number} · ${item.status}` }))} value={salesOrderId} onChange={setSalesOrderId} />
    {order?.items.map((line, index) => <label key={line.id}>Dispatch line {index + 1} (max {Number(line.quantity) - Number(line.dispatched_qty ?? 0)})
      <input type="number" min="0" max={Number(line.quantity) - Number(line.dispatched_qty ?? 0)} step="any" value={quantities[line.id] ?? 0}
        onChange={(event) => setQuantities({ ...quantities, [line.id]: Number(event.target.value) })} />
    </label>)}
    {validation && <div className="form-error" role="alert">{validation}</div>}
    <WorkflowError error={save.error} />
    <div className="modal-actions"><button className="primary" disabled={!salesOrderId || save.isPending}>{save.isPending ? "Saving..." : "Create delivery"}</button></div>
  </form>;
}

function PaymentForm({ onSaved }: { onSaved: () => void }) {
  const [direction, setDirection] = useState<"receipt" | "payment">("receipt");
  const [partyId, setPartyId] = useState("");
  const [amount, setAmount] = useState(0);
  const [method, setMethod] = useState("bank_transfer");
  const [allocations, setAllocations] = useState<AllocationRow[]>([]);
  const [validation, setValidation] = useState("");
  const queryClient = useQueryClient();
  const parties = useQuery({ queryKey: queryKeys.parties, queryFn: async () => (await api.get("/api/v1/parties", { params: { size: 100 } })).data.items as Party[] });
  const kind = direction === "receipt" ? "sales" : "purchase";
  const invoices = useQuery({
    queryKey: queryKeys.invoices(kind),
    queryFn: async () => (await api.get("/api/v1/invoices", { params: { kind } })).data as Invoice[],
  });
  const availableInvoices = (invoices.data ?? []).filter((invoice) => invoice.party_id === partyId && Number(invoice.outstanding) > 0);
  const eligibleParties = (parties.data ?? []).filter((party) => party.kind === (direction === "receipt" ? "customer" : "supplier") || party.kind === "both");
  const save = useMutation({
    mutationFn: () => api.post("/api/v1/payments", {
      direction, party_id: partyId, amount, method, payment_date: new Date().toISOString().slice(0, 10),
      allocations: allocations.filter((allocation) => allocation.invoice_id && allocation.amount > 0),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.payments });
      await queryClient.invalidateQueries({ queryKey: queryKeys.invoices(kind) });
      await queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
      onSaved();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    const allocated = allocations.reduce((sum, item) => sum + (item.invoice_id ? Number(item.amount) : 0), 0);
    if (!partyId || amount <= 0 || allocated > amount || allocations.some((item) => !item.invoice_id || item.amount <= 0)) {
      setValidation("Choose a party and positive amount. Allocations must be valid and cannot exceed the payment.");
      return;
    }
    setValidation("");
    save.mutate();
  }
  if (parties.isLoading || invoices.isLoading) return <div className="loading">Loading payment options...</div>;
  if (parties.error || invoices.error) return <div className="error-box" role="alert">Unable to load payment options.</div>;
  return <form className="workflow-form" onSubmit={submit}>
    <label>Payment direction<select value={direction} onChange={(event) => { setDirection(event.target.value as "receipt" | "payment"); setPartyId(""); setAllocations([]); }}>
      <option value="receipt">Customer receipt</option><option value="payment">Supplier payment</option>
    </select></label>
    <SearchableSelect label={direction === "receipt" ? "Customer" : "Supplier"}
      options={eligibleParties.map((party) => ({ value: party.id, label: `${party.code} · ${party.name}` }))}
      value={partyId} onChange={(value) => { setPartyId(value); setAllocations([]); }} />
    <label>Amount<input type="number" min="0.01" step="0.01" value={amount || ""} onChange={(event) => setAmount(Number(event.target.value))} required /></label>
    <label>Method<select value={method} onChange={(event) => setMethod(event.target.value)}>
      <option value="bank_transfer">Bank transfer</option><option value="cash">Cash</option><option value="cheque">Cheque</option><option value="upi">UPI</option>
    </select></label>
    <PaymentAllocationTable invoices={availableInvoices} rows={allocations} onChange={setAllocations} />
    <p className="form-hint">Any amount not allocated now remains as a party advance and can be allocated later.</p>
    {validation && <div className="form-error" role="alert">{validation}</div>}
    <WorkflowError error={save.error} />
    <div className="modal-actions"><button className="primary" disabled={save.isPending}>{save.isPending ? "Posting..." : "Post payment"}</button></div>
  </form>;
}

export function AllocatePaymentForm({ payment, onSaved, onClose }: {
  payment: { id: string; direction: "receipt" | "payment"; party_id: string; amount: number; allocated_amount: number };
  onSaved: () => void;
  onClose: () => void;
}) {
  const [allocations, setAllocations] = useState<AllocationRow[]>([]);
  const [validation, setValidation] = useState("");
  const kind = payment.direction === "receipt" ? "sales" : "purchase";
  const invoices = useQuery({
    queryKey: queryKeys.invoices(kind),
    queryFn: async () => (await api.get("/api/v1/invoices", { params: { kind } })).data as Invoice[],
  });
  const queryClient = useQueryClient();
  const available = useMemo(() => (invoices.data ?? []).filter((invoice) => invoice.party_id === payment.party_id && invoice.outstanding > 0), [invoices.data, payment.party_id]);
  const save = useMutation({
    mutationFn: () => api.post(`/api/v1/payments/${payment.id}/allocations`, { allocations }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.payments });
      await queryClient.invalidateQueries({ queryKey: queryKeys.invoices(kind) });
      await queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
      onSaved();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    const total = allocations.reduce((sum, row) => sum + Number(row.amount), 0);
    const remaining = Number(payment.amount) - Number(payment.allocated_amount);
    if (!allocations.length || allocations.some((row) => !row.invoice_id || row.amount <= 0) || total > remaining) {
      setValidation("Choose valid invoices and amounts that do not exceed the unallocated balance.");
      return;
    }
    setValidation("");
    save.mutate();
  }
  return <Modal title="Allocate payment advance" onClose={onClose} wide>
    {invoices.isLoading ? <div className="loading">Loading invoices...</div> : invoices.error ? <div className="error-box" role="alert">Unable to load invoices.</div> :
      <form className="workflow-form" onSubmit={submit}>
        <p>Unallocated balance: ₹{Number(payment.amount) - Number(payment.allocated_amount)}</p>
        <PaymentAllocationTable invoices={available} rows={allocations} onChange={setAllocations} />
        {validation && <div className="form-error" role="alert">{validation}</div>}
        <WorkflowError error={save.error} />
        <div className="modal-actions"><button type="submit" className="primary" disabled={!allocations.length || save.isPending}>
          {save.isPending ? "Allocating..." : "Allocate"}
        </button></div>
      </form>}
  </Modal>;
}

export default function DocumentWorkflow({ kind, initialOrder, onClose, onSaved }: {
  kind: WorkflowKind;
  initialOrder?: EditableOrder;
  onClose: () => void;
  onSaved: () => void;
}) {
  let form;
  if (kind === "purchase" || kind === "sales") form = <OrderForm kind={kind} initialOrder={initialOrder} onSaved={onSaved} />;
  else if (kind === "goods-receipts") form = <GoodsReceiptForm onSaved={onSaved} />;
  else if (kind === "purchase-invoices" || kind === "sales-invoices") form = <InvoiceForm kind={kind} onSaved={onSaved} />;
  else if (kind === "deliveries") form = <DeliveryForm onSaved={onSaved} />;
  else form = <PaymentForm onSaved={onSaved} />;
  return <Modal title={initialOrder ? `Edit ${initialOrder.number}` : titles[kind]} onClose={onClose} wide>{form}</Modal>;
}
