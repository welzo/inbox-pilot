/**
 * Application entry point.
 *
 * Renders the React app into the #root div in index.html.
 * Imports Tailwind CSS for styling.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles/index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
