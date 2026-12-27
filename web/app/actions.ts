"use server";

import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { call } from "@/lib/api";

export type Result = { error: string } | null;

export async function decide(id: number, _: Result, form: FormData): Promise<Result> {
  const send = form.get("do") === "send";
  const text = String(form.get("text") ?? "").trim();
  if (send && !text) return { error: "Write a reply first." };
  const res = await call(`/enquiries/${id}/${send ? "send" : "reject"}`, {
    method: "POST", body: send ? JSON.stringify({ text }) : undefined,
  });
  if (res.status === 409) return { error: "A colleague has already dealt with this one." };
  if (!res.ok) return { error: "That did not work. Your text is still here, so please try again." };
  revalidatePath("/");
  redirect("/");
}
