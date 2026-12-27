import { notFound } from "next/navigation";
import { call, LABELS, type Enquiry } from "@/lib/api";
import { ReplyForm } from "./reply-form";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const res = await call(`/enquiries/${id}`);
  if (res.status === 404) notFound();
  if (!res.ok) throw new Error(`The agent answered ${res.status}`);
  const e: Enquiry = await res.json();
  const open = e.status === "waiting" || e.status === "person";
  const seconds = e.events.reduce((sum, s) => sum + s.ms, 0) / 1000;
  return (
    <>
      <p className={`status ${e.status}`}>{LABELS[e.status]}</p>
      <h1>{e.question}</h1>
      {e.reason && <p className="note">{e.reason}</p>}
      <div className="columns">
        <section>
          <h2>{open ? "Reply" : e.status === "sent" ? `Sent by ${e.decided_by}` : `Not sent, decided by ${e.decided_by}`}</h2>
          {open ? <ReplyForm id={e.id} draft={e.draft ?? ""} /> : <p className="final">{e.final ?? "No reply was sent."}</p>}
        </section>
        <section>
          <h2>What the agent read</h2>
          {e.evidence.length === 0 && <p>Nothing.</p>}
          {e.evidence.map((text, i) => <pre key={i}>{text}</pre>)}
          <h2>What it did</h2>
          <ol>{e.events.map((s, i) => <li key={i} className={s.ok ? "" : "bad"}>{s.kind}: {s.name}{s.ok ? "" : " (stopped or failed)"}</li>)}</ol>
          <p>{seconds.toFixed(1)} seconds in total</p>
        </section>
      </div>
    </>
  );
}
