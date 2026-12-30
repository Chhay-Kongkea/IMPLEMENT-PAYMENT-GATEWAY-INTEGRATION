import { EmbeddedCheckout, EmbeddedCheckoutProvider } from "@stripe/react-stripe-js";
import type { Stripe } from "@stripe/stripe-js";

interface StripeEmbeddedModeProps {
  stripePromise: Promise<Stripe | null>;
  clientSecret: string;
}

export function StripeEmbeddedMode({ stripePromise, clientSecret }: StripeEmbeddedModeProps) {
  return (
    <EmbeddedCheckoutProvider stripe={stripePromise} options={{ clientSecret }}>
      <EmbeddedCheckout />
    </EmbeddedCheckoutProvider>
  );
}
