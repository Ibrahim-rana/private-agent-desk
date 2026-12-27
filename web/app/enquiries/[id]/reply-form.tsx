"use client";

import { useActionState, useState } from "react";
import { decide } from "@/app/actions";

export function ReplyForm({ id, draft }: { id: number; draft: string }) {
  const [text, setText] = useState(draft);
  const [result, action, busy] = useActionState(decide.bind(null, id), null);
  return (
    <form action={action}>
      <label htmlFor="text">{draft ? "Check every fact against what the agent read, then edit or send." : "The agent did not write a draft."}</label>
      <textarea id="text" name="text" rows={7} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />
      {result && <p role="alert" className="note">{result.error}</p>}
      <div className="buttons">
        <button name="do" value="send" disabled={busy || !text.trim()}>{text.trim() === draft.trim() && draft ? "Send as it is" : "Send my version"}</button>
        <button name="do" value="reject" className="quiet" disabled={busy}>Do not send</button>
      </div>
    </form>
  );
}
