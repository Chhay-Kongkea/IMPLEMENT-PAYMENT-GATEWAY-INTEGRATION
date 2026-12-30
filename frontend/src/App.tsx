import { useEffect, useMemo, useState } from "react";
import { loadStripe, type Stripe } from "@stripe/stripe-js";
import { CheckoutPage } from "./pages/CheckoutPage";
import { ReturnPage } from "./pages/ReturnPage";
import { StripeModesPage } from "./pages/StripeModesPage";
import { fetchStripeConfig } from "./services/api";
import type { OrderSummaryData } from "./types/payment";

const DEMO_ORDER: OrderSummaryData = {
  orderId: "ORD-2026-0001",
  description: "ISTAD Advance Course Bundle",
  amount: 1.0,
  currency: "USD",
  items: [
    { name: "FastAPI Payment Gateway Kit", qty: 1, price: 0.75 },
    { name: "Service Fee", qty: 1, price: 0.25 },
  ],
};

export function App() {
  const [tab, setTab] = useState<"checkout" | "modes">("checkout");
  const [publishableKey, setPublishableKey] = useState<string>("");

  const returnPaymentId = useMemo(() => {
    const params = new URLSearchParams(window.location.search);
    if (window.location.pathname.includes("/payments/return")) {
      return params.get("payment_id");
    }
    return null;
  }, []);

  useEffect(() => {
    fetchStripeConfig()
      .then((cfg) => {
        if (cfg.publishable_key) setPublishableKey(cfg.publishable_key);
      })
      .catch(() => {

      });
  }, []);

  const stripePromise: Promise<Stripe | null> | null = useMemo(() => {
    const key = publishableKey || (import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY as string | undefined);
    return key ? loadStripe(key) : null;
  }, [publishableKey]);

  const handleBackHome = () => {
    window.history.pushState({}, "", "/");
    window.location.reload();
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" />
          <span>ISTAD Payment Gateway</span>
        </div>
        {!returnPaymentId && (
          <nav className="nav-tabs" aria-label="Checkout views">
            <button
              className={`nav-tab ${tab === "checkout" ? "active" : ""}`}
              onClick={() => setTab("checkout")}
            >
              Custom Checkout (Elements + KHQR)
            </button>
            <button
              className={`nav-tab ${tab === "modes" ? "active" : ""}`}
              onClick={() => setTab("modes")}
            >
              Stripe UI Modes
            </button>
          </nav>
        )}
      </header>

      {returnPaymentId ? (
        <ReturnPage paymentId={returnPaymentId} onBackHome={handleBackHome} />
      ) : tab === "checkout" ? (
        <CheckoutPage order={DEMO_ORDER} stripePromise={stripePromise} />
      ) : (
        <StripeModesPage order={DEMO_ORDER} stripePromise={stripePromise} />
      )}
    </div>
  );
}

export default App;
