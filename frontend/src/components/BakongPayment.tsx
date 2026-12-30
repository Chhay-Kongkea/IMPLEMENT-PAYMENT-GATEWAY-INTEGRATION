import { useEffect, useState } from "react";
import { checkBakongPayment, getApiUrl, regenerateBakongQr } from "../services/api";
import type { PaymentResponse } from "../types/payment";

interface BakongPaymentProps {
  payment: PaymentResponse;
  onPaymentChange: (next: PaymentResponse) => void;
}

const POLL_INTERVAL_MS = 12_000;

export function BakongPayment({ payment, onPaymentChange }: BakongPaymentProps) {
  const [secondsLeft, setSecondsLeft] = useState<number>(() => computeSecondsLeft(payment.expires_at));
  const [checking, setChecking] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSecondsLeft(computeSecondsLeft(payment.expires_at));
    if (payment.status !== "PENDING") return;

    const tick = window.setInterval(() => {
      const remaining = computeSecondsLeft(payment.expires_at);
      setSecondsLeft(remaining);
      if (remaining === 0) {
        window.clearInterval(tick);
      }
    }, 1000);

    return () => window.clearInterval(tick);
  }, [payment.id, payment.expires_at, payment.status]);

  useEffect(() => {
    if (payment.status !== "PENDING" || secondsLeft <= 0) return;

    const poll = window.setInterval(async () => {
      try {
        const updated = await checkBakongPayment(payment.id);
        onPaymentChange(updated);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not check Bakong status.");
      }
    }, POLL_INTERVAL_MS);

    return () => window.clearInterval(poll);
  }, [payment.id, payment.status, secondsLeft > 0, onPaymentChange]);

  const handleManualCheck = async () => {
    setError(null);
    setChecking(true);
    try {
      const updated = await checkBakongPayment(payment.id);
      onPaymentChange(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status check failed.");
    } finally {
      setChecking(false);
    }
  };

  const handleRegenerate = async () => {
    setError(null);
    setRegenerating(true);
    try {
      const next = await regenerateBakongQr(payment.id);
      onPaymentChange(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate new QR.");
    } finally {
      setRegenerating(false);
    }
  };

  const isExpired = payment.status === "EXPIRED" || (payment.status === "PENDING" && secondsLeft <= 0);
  const formattedCountdown = `${String(Math.floor(secondsLeft / 60)).padStart(2, "0")}:${String(
    secondsLeft % 60
  ).padStart(2, "0")}`;

  return (
    <div className="qr-panel">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <strong>Bakong KHQR</strong>
        <span className={`badge badge-${payment.status.toLowerCase()}`}>
          {isExpired && payment.status === "PENDING" ? "EXPIRED" : payment.status}
        </span>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {payment.status === "PAID" ? (
        <div className="alert alert-success">
          <strong>Payment confirmed!</strong>
          <div className="mono" style={{ marginTop: 6 }}>
            Ref: {payment.transaction_ref}
          </div>
        </div>
      ) : isExpired ? (
        <div style={{ padding: "18px 0" }}>
          <div className="alert alert-error">This KHQR has expired. Generate a new QR code to try again.</div>
          <button className="btn btn-bakong" onClick={handleRegenerate} disabled={regenerating}>
            {regenerating ? "Generating..." : "Generate New KHQR"}
          </button>
        </div>
      ) : (
        <>
          {payment.qr_image_url && (
            <img
              src={getApiUrl(payment.qr_image_url)}
              alt={`Bakong KHQR for order ${payment.order_id}`}
            />
          )}
          <div style={{ fontSize: "1.4rem", fontWeight: 700, marginTop: 10 }}>
            {payment.currency === "KHR"
              ? `${Number(payment.amount).toLocaleString()} KHR`
              : `$${Number(payment.amount).toFixed(2)} USD`}
          </div>
          <p className="muted" style={{ margin: "6px 0" }}>
            Expires in <strong>{formattedCountdown}</strong>
          </p>
          <p className="mono muted" style={{ marginBottom: 12 }}>
            MD5: {payment.khqr_md5}
          </p>
          <div style={{ display: "flex", gap: 10, justifyContent: "center", flexWrap: "wrap" }}>
            <button className="btn btn-secondary" onClick={handleManualCheck} disabled={checking}>
              {checking ? "Checking..." : "I Have Paid — Check Status"}
            </button>
            {payment.deeplink && (
              <a className="btn btn-bakong" href={payment.deeplink} style={{ width: "auto", textDecoration: "none" }}>
                Open Bakong App
              </a>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function computeSecondsLeft(expiresAt: string | null): number {
  if (!expiresAt) return 0;
  const diff = Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000);
  return Math.max(0, diff);
}
