import { useState } from "react";
import type { Stripe } from "@stripe/stripe-js";
import { OrderSummary } from "../components/OrderSummary";
import { StripeElementsMode } from "../components/StripeElementsMode";
import { StripeEmbeddedMode } from "../components/StripeEmbeddedMode";
import { StripeFormMode } from "../components/StripeFormMode";
import { createPayment } from "../services/api";
import type { OrderSummaryData, PaymentResponse, StripeUIMode } from "../types/payment";

interface StripeModesPageProps {
  order: OrderSummaryData;
  stripePromise: Promise<Stripe | null> | null;
}

const MODE_LABELS: Record<StripeUIMode, { title: string; description: string }> = {
  embedded_page: {
    title: "embedded_page",
    description: "Full Stripe Checkout page rendered inside your website via EmbeddedCheckout.",
  },
  form: {
    title: "form",
    description: "Stripe Checkout form rendered inside your own page layout.",
  },
  elements: {
    title: "elements",
    description: "Fully custom payment page built with Stripe PaymentElement styled to match your brand.",
  },
};

export function StripeModesPage({ order, stripePromise }: StripeModesPageProps) {
  const [mode, setMode] = useState<StripeUIMode>("embedded_page");
  const [payment, setPayment] = useState<PaymentResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleStartSession = async (targetMode: StripeUIMode) => {
    setMode(targetMode);
    setPayment(null);
    setError(null);
    setLoading(true);
    try {
      const created = await createPayment({
        order_id: `${order.orderId}-${targetMode}`,
        amount: order.amount,
        currency: order.currency,
        method: "STRIPE",
        description: `${order.description} (${targetMode})`,
        ui_mode: targetMode,
      });
      setPayment(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create Stripe Checkout Session.");
    } finally {
      setLoading(false);
    }
  };

  const amountLabel =
    order.currency === "KHR"
      ? `${Math.round(order.amount).toLocaleString()} KHR`
      : `$${order.amount.toFixed(2)} USD`;

  return (
    <div className="checkout-grid">
      <section className="card">
        <h2>Stripe UI Modes Demo (Section B)</h2>
        <p className="muted">
          Compare the 3 Checkout Session UI modes added in API version <code>2026-03-25.dahlia</code>.
        </p>

        <div className="mode-pills">
          {(Object.keys(MODE_LABELS) as StripeUIMode[]).map((item) => (
            <button
              key={item}
              className={`btn ${mode === item ? "btn-primary" : "btn-secondary"}`}
              style={{ width: "auto" }}
              onClick={() => handleStartSession(item)}
              disabled={loading}
            >
              {MODE_LABELS[item].title}
            </button>
          ))}
        </div>

        <p className="muted">{MODE_LABELS[mode].description}</p>

        {error && <div className="alert alert-error">{error}</div>}

        {loading && <div className="alert alert-info">Creating Stripe Checkout Session ({mode})...</div>}

        {!loading && payment && stripePromise && payment.stripe_client_secret && (
          <>
            {mode === "embedded_page" && (
              <StripeEmbeddedMode
                stripePromise={stripePromise}
                clientSecret={payment.stripe_client_secret}
              />
            )}
            {mode === "form" && (
              <StripeFormMode
                stripePromise={stripePromise}
                clientSecret={payment.stripe_client_secret}
              />
            )}
            {mode === "elements" && (
              <StripeElementsMode
                stripePromise={stripePromise}
                clientSecret={payment.stripe_client_secret}
                paymentId={payment.id}
                amountLabel={amountLabel}
              />
            )}
          </>
        )}

        {!loading && !payment && !error && (
          <div className="alert alert-info">
            Select a Stripe UI mode above to create a Checkout Session via <code>POST /api/payments</code>.
          </div>
        )}
      </section>

      <OrderSummary order={order} />
    </div>
  );
}
