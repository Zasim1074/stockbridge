import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api, apiErrorMessage } from "../services/apiClient";

type ReportKind = "general-ledger" | "trial-balance" | "profit-and-loss" | "balance-sheet" | "cash-book" | "bank-book" | "gst-summary" | "receivables-ageing" | "payables-ageing" | "chart-of-accounts";
type ReportRow = Record<string, string | number | null>;

const reports: Array<{ value: ReportKind; label: string }> = [
  { value: "general-ledger", label: "General ledger" },
  { value: "trial-balance", label: "Trial balance" },
  { value: "profit-and-loss", label: "Profit and loss" },
  { value: "balance-sheet", label: "Balance sheet" },
  { value: "receivables-ageing", label: "Receivables ageing" },
  { value: "payables-ageing", label: "Payables ageing" },
  { value: "cash-book", label: "Cash book" },
  { value: "bank-book", label: "Bank book" },
  { value: "gst-summary", label: "GST summary" },
  { value: "chart-of-accounts", label: "Chart of accounts" },
];

function reportRows(kind: ReportKind, data: Record<string, unknown>): ReportRow[] {
  if (kind === "receivables-ageing" || kind === "payables-ageing" || kind === "chart-of-accounts") {
    return data as unknown as ReportRow[];
  }
  if (kind === "profit-and-loss") {
    const income = (data.income as ReportRow[] | undefined) ?? [];
    const expenses = (data.expenses as ReportRow[] | undefined) ?? [];
    return [
      ...income.map((row) => ({ section: "Income", ...row })),
      { section: "Income total", balance: Number(data.income_total ?? 0) },
      ...expenses.map((row) => ({ section: "Expense", ...row })),
      { section: "Expense total", balance: Number(data.expense_total ?? 0) },
      { section: "Net profit", balance: Number(data.net_profit ?? 0) },
    ];
  }
  if (kind === "balance-sheet") {
    const assets = (data.assets as ReportRow[] | undefined) ?? [];
    const liabilities = (data.liabilities as ReportRow[] | undefined) ?? [];
    const equity = (data.equity as ReportRow[] | undefined) ?? [];
    return [
      ...assets.map((row) => ({ section: "Asset", ...row })),
      { section: "Total assets", balance: Number(data.asset_total ?? 0) },
      ...liabilities.map((row) => ({ section: "Liability", ...row })),
      ...equity.map((row) => ({ section: "Equity", ...row })),
      { section: "Retained earnings", balance: Number(data.retained_earnings ?? 0) },
      { section: "Liabilities and equity", balance: Number(data.liabilities_and_equity ?? 0) },
      { section: "Unreconciled difference", balance: Number(data.difference ?? 0) },
    ];
  }
  if (kind === "gst-summary") return data as unknown as ReportRow[];
  return (data.items as ReportRow[] | undefined) ?? [];
}

function display(value: string | number | null) {
  if (typeof value === "number") return value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  return value ?? "—";
}

export default function Reports() {
  const [kind, setKind] = useState<ReportKind>("trial-balance");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const query = useQuery({
    queryKey: ["reports", kind, fromDate, toDate],
    queryFn: async () => {
      if (kind === "receivables-ageing" || kind === "payables-ageing") {
        return (await api.get("/api/v1/reports/ageing", {
          params: { kind: kind === "receivables-ageing" ? "sales" : "purchase" },
        })).data as Record<string, unknown>;
      }
      if (kind === "chart-of-accounts") {
        return (await api.get("/api/v1/accounts")).data as Record<string, unknown>;
      }
      const dateParams = kind === "trial-balance" || kind === "balance-sheet"
        ? { as_of: toDate || undefined }
        : { from_date: fromDate || undefined, to_date: toDate || undefined };
      return (await api.get(`/api/v1/reports/${kind}`, { params: dateParams })).data as Record<string, unknown>;
    },
  });
  const rows = query.data ? reportRows(kind, query.data) : [];
  const columns = rows.length ? Object.keys(rows[0]) : [];

  async function downloadCsv() {
    if (kind === "chart-of-accounts") {
      const response = await api.get("/api/v1/reports/export.csv", { params: { report: kind }, responseType: "blob" });
      download(response.data);
      return;
    }
    const params = kind === "trial-balance" || kind === "balance-sheet"
      ? { report: kind, as_of: toDate || undefined }
      : { report: kind, from_date: fromDate || undefined, to_date: toDate || undefined };
    const response = await api.get("/api/v1/reports/export.csv", { params, responseType: "blob" });
    download(response.data);
  }

  function download(blob: Blob) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${kind}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  return <>
    <div className="page-heading"><div><p>Finance</p><h1>Reports</h1></div>
      <button className="primary" onClick={() => void downloadCsv()} disabled={query.isLoading || query.isError}>
        <Download size={16} />Export CSV
      </button>
    </div>
    <section className="panel">
      <div className="report-filters">
        <label>Report<select value={kind} onChange={(event) => setKind(event.target.value as ReportKind)}>
          {reports.map((report) => <option key={report.value} value={report.value}>{report.label}</option>)}
        </select></label>
        {kind !== "trial-balance" && kind !== "balance-sheet" && <>
          <label>From<input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} /></label>
          <label>To<input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} /></label>
        </>}
        {(kind === "trial-balance" || kind === "balance-sheet") &&
          <label>As of<input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} /></label>}
      </div>
      {query.isLoading ? <div className="loading">Loading report...</div>
        : query.error ? <div className="error-box" role="alert">{apiErrorMessage(query.error, "Unable to load this report.")}</div>
        : !rows.length ? <div className="empty">No journal-backed report data for this period.</div>
        : <div className="table-wrap"><table><thead><tr>{columns.map((column) =>
          <th key={column}>{column.replaceAll("_", " ")}</th>)}</tr></thead>
          <tbody>{rows.map((row, index) => <tr key={index}>{columns.map((column) =>
            <td key={column}>{display(row[column])}</td>)}</tr>)}</tbody>
        </table></div>}
      {kind === "balance-sheet" && query.data && Number(query.data.difference ?? 0) !== 0 &&
        <p className="form-error report-warning" role="alert">This balance sheet does not currently balance. Review the underlying postings before relying on it.</p>}
    </section>
  </>;
}
