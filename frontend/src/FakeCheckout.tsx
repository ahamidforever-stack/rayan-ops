import { useState } from "react";
import { api } from "./api";

/** Stands in for Stripe's hosted page while the system runs on the fake provider (development, demos, tests).
 *  It never asks for card details. The real hosted page is on stripe.com. */
export default function FakeCheckout() {
  const sid = new URLSearchParams(window.location.search).get("session") ?? "";
  const [error, setError] = useState("");
  async function finish(paid: boolean) {
    setError("");
    try {
      await api("/api/parent/dev/fake-complete", "POST", { session_id: sid, paid });
      window.location.href = paid ? `/?pay=done&session_id=${encodeURIComponent(sid)}` : "/?pay=cancelled";
    } catch (e) { setError((e as Error).message); }
  }
  return (
    <main className="portal">
      <h1>Practice payment page</h1>
      <p>This is a practice page that stands in for the secure payment page. No card is used and no money moves.</p>
      <button onClick={() => finish(true)}>Pretend to pay</button>{" "}
      <button onClick={() => finish(false)}>Cancel</button>
      <p className="error" role="alert">{error}</p>
    </main>
  );
}
