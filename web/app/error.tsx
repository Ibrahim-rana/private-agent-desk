"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return <><h1>The agent is not answering</h1><p>No enquiry has been lost. Check that the agent service is running.</p><button onClick={reset}>Try again</button></>;
}
