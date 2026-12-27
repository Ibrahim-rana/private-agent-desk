import "server-only";
import { headers } from "next/headers";

export type Status = "working" | "waiting" | "person" | "sent" | "rejected";
export type Row = {
  id: number; desk: string; customer_id: string; question: string; status: Status; reason: string | null; created_at: string;
};
export type Step = { kind: string; name: string; ok: boolean; ms: number; tokens_in: number; tokens_out: number };
export type Enquiry = Row & {
  draft: string | null; final: string | null; sources: string[]; evidence: string[]; decided_by: string | null; events: Step[];
};

/** The signed-in person's name. proxy.ts has already checked the password. */
async function who(): Promise<string> {
  const basic = (await headers()).get("authorization")?.replace(/^Basic /, "") ?? "";
  return Buffer.from(basic, "base64").toString("utf8").split(":")[0] || "unknown";
}

/** Runs only on the server, so the staff key never reaches the browser. */
export async function call(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`${process.env.AGENT_URL ?? "http://127.0.0.1:8000"}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Staff-Key": process.env.STAFF_KEY ?? "", "X-Staff-Name": await who() },
  });
}

export const LABELS: Record<Status, string> = {
  working: "Working", waiting: "Check the draft", person: "Needs your reply", sent: "Sent", rejected: "Not sent",
};
