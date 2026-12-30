import { useState, type FormEvent } from "react";
import { Elements, PaymentElement, useElements, useStripe } from "@stripe/react-stripe-js";
import type { Stripe } from "@stripe/stripe-js";

interface StripeElementsModeProps {
  stripePromise: Promise<Stripe | null>;
  clientSecret: string;
  paymentId: string;
  amountLabel: string;
}

function ElementsCheckoutForm({
  paymentId,
  amountLabel,
}: {
  paymentId: string;
  amountLabel: string;
}) {
  const stripe = useStripe();
  const elements = useElements();
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!stripe || !elements) return;

    setSubmitting(true);
    setErrorMessage(null);

    const { error } = await stripe.confirmPayment({
      elements,
      confirmParams: {
        return_url: `${window.location.origin}/payments/return?payment_id=${paymentId}`,
      },
    });

    if (error) {
      setErrorMessage(error.message ?? "Payment failed. Please check your card details and try again.");
    }
    setSubmitting(false);
  };

  return (
    <form onSubmit={handleSubmit}>
      {errorMessage && <div className="alert alert-error">{errorMessage}</div>}
      <PaymentElement
        options={{
          layout: "tabs",
        }}
      />
      <button
        type="submit"
        className="btn btn-primary"
        style={{ marginTop: 18 }}
        disabled={!stripe || !elements || submitting}
      >
        {submitting ? "Processing..." : `Pay ${amountLabel}`}
      </button>
    </form>
  );
}

export function StripeElementsMode({
  stripePromise,
  clientSecret,
  paymentId,
  amountLabel,
}: StripeElementsModeProps) {
  return (
    <Elements
      stripe={stripePromise}
      options={{
        clientSecret,
        appearance: {
          theme: "stripe",
          variables: {
            colorPrimary: "#2563eb",
            colorBackground: "#ffffff",
            colorText: "#0f172a",
            borderRadius: "10px",
          },
        },
      }}
    >
      <ElementsCheckoutForm paymentId={paymentId} amountLabel={amountLabel} />
    </Elements>
  );
}
