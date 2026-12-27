import Link from "next/link";
import { call, LABELS, type Row } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function Queue() {
  const res = await call("/enquiries");
  if (!res.ok) throw new Error(`The agent answered ${res.status}`);
  const rows: Row[] = await res.json();
  const open = rows.filter((r) => r.status === "waiting" || r.status === "person");
  const done = rows.filter((r) => r.status === "sent" || r.status === "rejected");
  return (
    <>
      <h1>{open.length === 0 ? "Nothing is waiting" : `${open.length} waiting for you`}</h1>
      <List rows={open} />
      {done.length > 0 && <><h2>Finished</h2><List rows={done} /></>}
    </>
  );
}

function List({ rows }: { rows: Row[] }) {
  return (
    <ul className="queue">
      {rows.map((r) => (
        <li key={r.id}>
          <Link href={`/enquiries/${r.id}`}>
            <span className={`status ${r.status}`}>{LABELS[r.status]}</span>
            <strong>{r.question}</strong>
            <small>{r.desk}, {r.customer_id}{r.reason ? `. ${r.reason}` : ""}</small>
          </Link>
        </li>
      ))}
    </ul>
  );
}
