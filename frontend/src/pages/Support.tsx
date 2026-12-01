import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, LifeBuoy, Send } from "lucide-react";
import { api, apiErrorMessage } from "../services/apiClient";
import { statusVariant } from "../utils/status";

type Ticket = { id: string; subject: string; description: string; category: string; priority: string; status: string; created_at: string };
type Message = { from: "bot" | "user"; text: string };
type FAQ = { question: string; answer: string };
type ChatResponse = { answer: string; matched: boolean; suggested_question?: string };

export default function Support({ role }: { role: string }) {
  const client = useQueryClient();
  const [messages, setMessages] = useState<Message[]>([{ from: "bot", text: "Hi, I’m the StockBridge support assistant. Ask a question or choose a common issue below." }]);
  const [question, setQuestion] = useState("");
  const [ticketError, setTicketError] = useState("");
  const faqs = useQuery({ queryKey: ["support-faqs"], queryFn: async () => (await api.get("/api/v1/support/faqs")).data as FAQ[] });
  const tickets = useQuery({ queryKey: ["support-tickets"], queryFn: async () => (await api.get("/api/v1/support/tickets")).data as Ticket[] });
  const chat = useMutation({
    mutationFn: async (message: string) => (await api.post("/api/v1/support/chat", { message })).data as ChatResponse,
    onSuccess: (result) => setMessages((current) => [...current, { from: "bot", text: result.answer }]),
    onError: () => setMessages((current) => [...current, { from: "bot", text: "Support is temporarily unavailable. Please create a ticket below." }]),
  });
  const createTicket = useMutation({
    mutationFn: (payload: Record<string, string>) => api.post("/api/v1/support/tickets", payload),
    onSuccess: async () => { setTicketError(""); await client.invalidateQueries({ queryKey: ["support-tickets"] }); },
    onError: (error) => setTicketError(apiErrorMessage(error, "Unable to create the support ticket.")),
  });
  const updateTicket = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => api.patch(`/api/v1/support/tickets/${id}`, { status }),
    onSuccess: async () => client.invalidateQueries({ queryKey: ["support-tickets"] }),
  });

  function ask(text: string) {
    const clean = text.trim();
    if (!clean) return;
    setMessages((current) => [...current, { from: "user", text: clean }]);
    chat.mutate(clean);
    setQuestion("");
  }
  function submitTicket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    createTicket.mutate(Object.fromEntries(form.entries()) as Record<string, string>, { onSuccess: () => formElement.reset() });
  }

  return <>
    <div className="page-heading"><div><p>Help &amp; support</p><h1>Support center</h1></div></div>
    <div className="support-grid">
      <section className="panel support-chat">
        <div className="panel-heading"><div><span>Predefined help topics</span><h2>FAQ support assistant</h2><small>Answers come from a fixed help library; this is not an AI-powered assistant.</small></div><Bot size={19} /></div>
        <div className="chat-messages" aria-live="polite">{messages.map((message, index) => <div className={`chat-message ${message.from}`} key={index}>{message.text}</div>)}</div>
        <div className="quick-questions">{(faqs.data ?? []).slice(0, 4).map((item) => <button key={item.question} onClick={() => ask(item.question)} disabled={chat.isPending}>{item.question}</button>)}</div>
        <form className="chat-input" onSubmit={(event) => { event.preventDefault(); ask(question); }}><input aria-label="Ask support" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder={faqs.isLoading ? "Loading support topics…" : "Describe your issue…"} /><button className="primary" aria-label="Send question" disabled={chat.isPending}><Send size={16} /></button></form>
      </section>
      <section className="panel support-ticket-form">
        <div className="panel-heading"><div><span>Escalation</span><h2>Create a support ticket</h2></div><LifeBuoy size={19} /></div>
        <form className="workflow-form" onSubmit={submitTicket}>
          <label>Subject<input name="subject" minLength={3} maxLength={160} required /></label>
          <label>Category<select name="category" defaultValue="technical"><option value="account">Account</option><option value="billing">Billing</option><option value="inventory">Inventory</option><option value="orders">Orders</option><option value="payments">Payments</option><option value="technical">Technical</option><option value="other">Other</option></select></label>
          <label>Priority<select name="priority" defaultValue="normal"><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option></select></label>
          <label>Description<textarea name="description" minLength={10} maxLength={4000} required /></label>
          {ticketError && <div className="form-error" role="alert">{ticketError}</div>}
          <div className="modal-actions"><button className="primary" disabled={createTicket.isPending}>{createTicket.isPending ? "Submitting…" : "Submit ticket"}</button></div>
        </form>
      </section>
    </div>
    <section className="panel support-register">
      <div className="panel-heading"><div><span>{role === "owner" ? "Organization queue" : "Your requests"}</span><h2>Support tickets</h2></div></div>
      {tickets.isLoading ? <div className="loading">Loading tickets…</div> : tickets.error ? <div className="error-box">Unable to load support tickets.</div> : !tickets.data?.length ? <div className="empty">No support tickets yet.</div> : <div className="table-wrap"><table><thead><tr><th>Created</th><th>Subject</th><th>Category</th><th>Priority</th><th>Status</th>{role === "owner" && <th>Manage</th>}</tr></thead><tbody>{tickets.data.map((ticket) => <tr key={ticket.id}><td>{new Date(ticket.created_at).toLocaleDateString()}</td><td><strong>{ticket.subject}</strong></td><td>{ticket.category}</td><td>{ticket.priority}</td><td><span className={`badge ${statusVariant(ticket.status)}`}>{ticket.status.replaceAll("_", " ")}</span></td>{role === "owner" && <td><select aria-label={`Status for ${ticket.subject}`} value={ticket.status} onChange={(event) => updateTicket.mutate({ id: ticket.id, status: event.target.value })}><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select></td>}</tr>)}</tbody></table></div>}
    </section>
  </>;
}
