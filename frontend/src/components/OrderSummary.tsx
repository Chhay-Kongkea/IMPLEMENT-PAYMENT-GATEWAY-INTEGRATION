import type { OrderSummaryData } from "../types/payment";

interface OrderSummaryProps {
  order: OrderSummaryData;
}

export function OrderSummary({ order }: OrderSummaryProps) {
  const formatMoney = (value: number) =>
    order.currency === "KHR"
      ? `${Math.round(value).toLocaleString()} KHR`
      : `$${value.toFixed(2)} USD`;

  return (
    <aside className="card">
      <h3>Order Summary</h3>
      <p className="muted">Order ID: {order.orderId}</p>
      {order.items.map((item) => (
        <div key={item.name} className="summary-row">
          <span>
            {item.name} x {item.qty}
          </span>
          <strong>{formatMoney(item.price * item.qty)}</strong>
        </div>
      ))}
      <div className="summary-total">
        <span>Total</span>
        <span>{formatMoney(order.amount)}</span>
      </div>
      <p className="muted" style={{ marginTop: 14 }}>
        Payment status is always verified server-side via Bakong Open API or signed Stripe webhook.
      </p>
    </aside>
  );
}
