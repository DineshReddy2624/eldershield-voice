"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "true";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            retry: 1,
          },
        },
      })
  );

  // Wait for MSW worker before rendering queries when NEXT_PUBLIC_USE_MOCKS=true
  const [mocksReady, setMocksReady] = useState(!USE_MOCKS);

  useEffect(() => {
    if (!USE_MOCKS) return;
    let active = true;
    import("@/mocks/browser")
      .then(({ worker }) =>
        worker.start({
          onUnhandledRequest: "bypass",
        })
      )
      .then(() => {
        if (active) setMocksReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  if (!mocksReady) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-2xl font-semibold">
        Loading ElderShield Voice...
      </div>
    );
  }

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
