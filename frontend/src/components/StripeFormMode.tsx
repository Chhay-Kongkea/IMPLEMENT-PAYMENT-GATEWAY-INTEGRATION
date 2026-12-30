import { EmbeddedCheckout, EmbeddedCheckoutProvider } from "@stripe/react-stripe-js";
import type { Stripe } from "@stripe/stripe-js";

interface StripeFormModeProps {
  stripePromise: Promise<Stripe | null>;
  clientSecret: string;
}

export function StripeFormMode({ stripePromise, clientSecret }: StripeFormModeProps) {
  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12, background: "#fff" }}>
      <p className="muted" style={{ marginTop: 0 }}>
        Stripe <strong>form</strong> mode — checkout form embedded inside your custom page layout.
      </p>
      <EmbeddedCheckoutProvider stripe={stripePromise} options={{ clientSecret }}>
        <EmbeddedCheckout />
      </EmbeddedCheckoutProvider>
    </div>
  );
}
