import { createRoot } from "react-dom/client";
import { useEffect } from "react";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { api, client, explain, request, useUI, type Status } from "./core";
import { Wizard } from "./Wizard";
import { Drive } from "./Drive";
import "@fontsource-variable/manrope";
import "./style.css";

function App() {
  const { theme, lang } = useUI();
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dataset.theme = theme;
  }, [theme, lang]);
  const status = useQuery({
    queryKey: ["status"],
    queryFn: () => request<Status>("auth"),
    refetchInterval: (q) =>
      q.state.data?.stage === "starting"
        ? 800
        : q.state.data?.stage === "ready"
          ? 4000
          : false,
  });
  return (
    <>
      <Toaster
        theme={theme as "system" | "light" | "dark"}
        richColors
        position="bottom-right"
      />
      {status.data?.stage === "ready" ? (
        <Drive status={status.data} />
      ) : (
        <Wizard
          status={status.data}
          error={status.error ? explain(status.error.message) : ""}
        />
      )}
    </>
  );
}
async function start() {
  const token = new URLSearchParams(location.hash.slice(1)).get("access");
  if (token) {
    history.replaceState(null, "", "/");
    await fetch(api + "session", {
      method: "POST",
      headers: { "X-TeleDrive": "1" },
      body: token,
    });
  }
  createRoot(document.getElementById("root")!).render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}
void start();
