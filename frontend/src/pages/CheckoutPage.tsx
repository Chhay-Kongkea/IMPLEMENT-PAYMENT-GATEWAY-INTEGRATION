import { useState } from "react";
import type { Stripe } from "@stripe/stripe-js";
import { BakongPayment } from "../components/BakongPayment";
import { OrderSummary } from "../components/OrderSummary";
import { StripeElementsMode } from "../components/StripeElementsMode";
import { createPayment } from "../services/api";
import type { OrderSummaryData, PaymentMethod, PaymentResponse } from "../types/payment";

interface CheckoutPageProps {
  order: OrderSummaryData;
  stripePromise: Promise<Stripe | null> | null;
}

export function CheckoutPage({ order, stripePromise }: CheckoutPageProps) {
  const [method, setMethod] = useState<PaymentMethod>("BAKONG");
  const [payment, setPayment] = useState<PaymentResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSelectMethod = (next: PaymentMethod) => {
    setMethod(next);
    setPayment(null);
    setError(null);
  };

  const handleCreatePayment = async () => {
    setError(null);
    setLoading(true);
    try {
      const created = await createPayment({
        order_id: order.orderId,
        amount: order.amount,
        currency: order.currency,
        method,
        description: order.description,
        ui_mode: "elements",
      });
      setPayment(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to initialize payment.");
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
        <h2>Choose Payment Method</h2>
        <div className="method-selector">
          <button
            type="button"
            className={`method-btn ${method === "BAKONG" ? "selected-bakong" : ""}`}
            onClick={() => handleSelectMethod("BAKONG")}
          >
            <strong>Bakong KHQR</strong>
            <span>Scan with any Cambodian bank app</span>
          </button>
          <button
            type="button"
            className={`method-btn ${method === "STRIPE" ? "selected-stripe" : ""}`}
            onClick={() => handleSelectMethod("STRIPE")}
          >
            <strong>Card / Stripe Elements</strong>
            <span>Visa, Mastercard & more (custom UI)</span>
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {!payment && (
          <button
            className={`btn ${method === "BAKONG" ? "btn-bakong" : "btn-primary"}`}
            onClick={handleCreatePayment}
            disabled={loading}
          >
            {loading
              ? "Preparing payment..."
              : method === "BAKONG"
              ? `Generate Bakong KHQR (${amountLabel})`
              : `Continue with Stripe Elements (${amountLabel})`}
          </button>
        )}

        {payment && method === "BAKONG" && (
          <BakongPayment payment={payment} onPaymentChange={setPayment} />
        )}

        {payment && method === "STRIPE" && (
          stripePromise && payment.stripe_client_secret ? (
            <StripeElementsMode
              stripePromise={stripePromise}
              clientSecret={payment.stripe_client_secret}
              paymentId={payment.id}
              amountLabel={amountLabel}
            />
          ) : (
            <div className="alert alert-info">
              Stripe publishable key or client_secret is missing. Configure{" "}
              <code>STRIPE_SECRET_KEY</code> and <code>STRIPE_PUBLISHABLE_KEY</code> in <code>.env</code>.
            </div>
          )
        )}
      </section>

      <OrderSummary order={order} />
    </div>
  );
}
