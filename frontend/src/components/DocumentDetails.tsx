import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../services/apiClient";
import { statusVariant } from "../utils/status";
import Modal from "./Modal";

type JsonObject = Record<string, unknown>;

function text(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function fieldText(key: string, value: unknown) {
  if (typeof value === "string" && (key.endsWith("_at") || key.endsWith("_date"))) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) return date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: key.endsWith("_at") ? "short" : undefined });
  }
  if (typeof value === "number" && ["amount", "total", "outstanding", "allocated_amount"].includes(key)) {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value);
  }
  return text(value);
}

function shortReference(value: unknown) {
  const result = text(value);
  return result.length > 18 ? `${result.slice(0, 8)}…${result.slice(-4)}` : result;
}

function recordSummary(value: unknown): string {
  if (Array.isArray(value)) return value.map(recordSummary).join(" · ");
  if (!value || typeof value !== "object") return text(value);
  const row = value as JsonObject;
  return [row.number, row.status, row.total ?? row.amount, row.description]
    .filter((item) => item !== undefined && item !== null)
    .map(text)
    .join(" · ") || text(row.id);
}

function hasDetails(value: unknown) {
  return value !== null && value !== undefined && (typeof value !== "object" || Object.keys(value as JsonObject).length > 0);
}

export default function DocumentDetails({ kind, id, onClose }: {
  kind: string;
  id: string;
  onClose: () => void;
}) {
  const [attachmentError, setAttachmentError] = useState("");
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["document-details", kind, id],
    queryFn: async () => (await api.get(`/api/v1/documents/${kind}/${id}`)).data as {
      document: JsonObject;
      related: Record<string, unknown>;
      audit: Array<{ action: string; created_at: string; details?: unknown }>;
    },
  });
  const attachments = useQuery({
    queryKey: ["document-attachments", kind, id],
    queryFn: async () => (await api.get(`/api/v1/documents/${kind}/${id}/attachments`)).data as Array<{
      id: string; original_name: string; content_type: string; size_bytes: number; created_at: string;
    }>,
  });
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return api.post(`/api/v1/documents/${kind}/${id}/attachments`, body);
    },
    onSuccess: async () => {
      setAttachmentError("");
      await client.invalidateQueries({ queryKey: ["document-attachments", kind, id] });
    },
    onError: (error) => setAttachmentError(apiErrorMessage(error, "Unable to upload attachment.")),
  });
  async function download(attachmentId: string, filename: string) {
    try {
      const response = await api.get(`/api/v1/attachments/${attachmentId}`, { responseType: "blob" });
      const url = URL.createObjectURL(response.data as Blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setAttachmentError(apiErrorMessage(error, "Unable to download attachment."));
    }
  }

  return (
    <Modal title="Transaction details" onClose={onClose} wide>
      {query.isLoading ? <div className="loading">Loading document...</div> : query.error || !query.data ? (
        <div className="error-box" role="alert">Unable to load transaction details.</div>
      ) : (
        <article className="document-print">
          <div className="print-controls"><button type="button" className="primary" onClick={() => window.print()}>Print or save PDF</button></div>
          <header className="document-heading">
            <p>StockBridge transaction record</p>
            <h1>{text(query.data.document.number)}</h1>
            <span className={`badge ${statusVariant(text(query.data.document.status))}`}>{text(query.data.document.status)}</span>
          </header>
          <dl className="document-fields">
            {Object.entries(query.data.document)
              .filter(([key, value]) => !["id", "organization_id", "created_by", "approved_by", "items"].includes(key) && !key.endsWith("_id")
                && (value === null || typeof value !== "object"))
              .map(([key, value]) => (
                <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{fieldText(key, value)}</dd></div>
              ))}
          </dl>
          {Array.isArray(query.data.document.items) && query.data.document.items.length > 0 && (
            <section><h2>Line items</h2><div className="table-wrap"><table>
              <thead><tr><th>Product</th><th>Quantity</th><th>Unit price</th><th>Line total</th></tr></thead>
              <tbody>{(query.data.document.items as JsonObject[]).map((item, index) => (
                <tr key={text(item.id ?? index)}>
                  <td title={text(item.product_id)}>{shortReference(item.product_id)}</td><td>{text(item.quantity ?? item.accepted_qty)}</td>
                  <td>{fieldText("amount", item.unit_price ?? item.unit_cost)}</td><td>{fieldText("amount", item.line_total)}</td>
                </tr>
              ))}</tbody>
            </table></div></section>
          )}
          {Object.entries(query.data.related).map(([name, value]) => {
            const items = Array.isArray(value) ? value : value ? [value] : [];
            if (!items.length) return null;
            return <section key={name}><h2>{name.replaceAll("_", " ")}</h2><ul className="document-related">
              {items.map((item, index) => <li key={index}>{recordSummary(item)}</li>)}
            </ul></section>;
          })}
          {query.data.audit.length > 0 && <section><h2>Audit history</h2><ol className="document-audit">
            {query.data.audit.map((entry, index) => <li key={`${entry.action}-${index}`}>
              <strong>{entry.action.replaceAll(".", " ").replaceAll("_", " ")}</strong>
              <time>{new Date(entry.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</time>
              {hasDetails(entry.details) && <small>{text(entry.details)}</small>}
            </li>)}
          </ol></section>}
          <section className="attachment-panel">
            <h2>Attachments and proof of delivery</h2>
            <label className="attachment-upload">Upload PDF, PNG, or JPEG (max 5 MB)
              <input type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                disabled={upload.isPending}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) upload.mutate(file);
                  event.target.value = "";
                }} />
            </label>
            {attachmentError && <p className="error-box" role="alert">{attachmentError}</p>}
            {attachments.isLoading ? <p>Loading attachments...</p> : attachments.error ? (
              <p className="muted">Attachments are unavailable for this account or document.</p>
            ) : (
              <ul className="document-related">{(attachments.data ?? []).map((attachment) => (
                <li key={attachment.id}>
                  <button type="button" className="link-button" onClick={() => void download(attachment.id, attachment.original_name)}>
                    {attachment.original_name}
                  </button>
                  <span> · {Math.ceil(attachment.size_bytes / 1024)} KB</span>
                </li>
              ))}</ul>
            )}
          </section>
        </article>
      )}
    </Modal>
  );
}
