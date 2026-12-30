import { useEffect, useState } from "react";
import { fetchPayment } from "../services/api";
import type { PaymentResponse } from "../types/payment";

interface ReturnPageProps {
  paymentId: string;
  onBackHome: () => void;
}

export function ReturnPage({ paymentId, onBackHome }: ReturnPageProps) {
  const [payment, setPayment] = useState<PaymentResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await fetchPayment(paymentId);
        if (active) setPayment(data);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not load payment.");
      }
    };
    void load();
    const timer = window.setInterval(() => {
      if (payment?.status === "PENDING") {
        void load();
      }
    }, 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [paymentId, payment?.status]);

  return (
    <section className="card" style={{ maxWidth: 620, margin: "0 auto" }}>
      <h2>Payment Result</h2>
      {error && <div className="alert alert-error">{error}</div>}
      {!payment && !error && <p className="muted">Verifying payment status with server...</p>}
      {payment && (
        <>
          <div style={{ marginBottom: 14 }}>
            <span className={`badge badge-${payment.status.toLowerCase()}`}>{payment.status}</span>
          </div>
          {payment.status === "PAID" && (
            <div className="alert alert-success">
              Your payment for order <strong>{payment.order_id}</strong> is confirmed by the server.
            </div>
          )}
          {payment.status === "PENDING" && (
            <div className="alert alert-info">
              Waiting for verified Stripe webhook confirmation. Returning to this page does not mark an order paid.
            </div>
          )}
          {(payment.status === "FAILED" || payment.status === "EXPIRED") && (
            <div className="alert alert-error">
              {payment.failure_reason ?? `Payment ${payment.status.toLowerCase()}. Please try again.`}
            </div>
          )}
          <div className="summary-row">
            <span>Payment ID</span>
            <span className="mono">{payment.id}</span>
          </div>
          <div className="summary-row">
            <span>Method</span>
            <strong>{payment.method}</strong>
          </div>
          <div className="summary-row">
            <span>Transaction Ref</span>
            <span className="mono">{payment.transaction_ref ?? "—"}</span>
          </div>
        </>
      )}
      <button className="btn btn-primary" style={{ marginTop: 20 }} onClick={onBackHome}>
        Back to Checkout
      </button>
    </section>
  );
}
