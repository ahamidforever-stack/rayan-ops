import { createRoot } from "react-dom/client";
import App from "./App";
import Kiosk from "./Kiosk";
import "./style.css";

createRoot(document.getElementById("root")!).render(window.location.pathname.startsWith("/kiosk") ? <Kiosk /> : <App />);
