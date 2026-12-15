import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./App";
import { AuthGate } from "./features/auth/auth";
import { LangProvider } from "./i18n";
import "./styles.css";

const queryClient = new QueryClient();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <LangProvider>
          <AuthGate>
            <App />
          </AuthGate>
        </LangProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
