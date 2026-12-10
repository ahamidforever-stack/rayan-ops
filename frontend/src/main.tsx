import { createRoot } from "react-dom/client";
import App from "./App";
import FakeCheckout from "./FakeCheckout";
import Kiosk from "./Kiosk";
import "./style.css";

const path = window.location.pathname;
createRoot(document.getElementById("root")!).render(path.startsWith("/kiosk") ? <Kiosk /> : path.startsWith("/fake-checkout") ? <FakeCheckout /> : <App />);

if ("serviceWorker" in navigator && (import.meta as ImportMeta & { env?: { PROD?: boolean } }).env?.PROD) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => undefined); });
}
