import type {
  CreatePaymentPayload,
  PaymentResponse,
  StripeConfigResponse,
} from "../types/payment";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.message) message = body.message;
    } catch {

    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export function getApiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export async function fetchStripeConfig(): Promise<StripeConfigResponse> {
  const res = await fetch(getApiUrl("/api/payments/stripe/config"));
  return handleResponse<StripeConfigResponse>(res);
}

export async function createPayment(payload: CreatePaymentPayload): Promise<PaymentResponse> {
  const res = await fetch(getApiUrl("/api/payments"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<PaymentResponse>(res);
}

export async function fetchPayment(paymentId: string): Promise<PaymentResponse> {
  const res = await fetch(getApiUrl(`/api/payments/${paymentId}`));
  return handleResponse<PaymentResponse>(res);
}

export async function checkBakongPayment(paymentId: string): Promise<PaymentResponse> {
  const res = await fetch(getApiUrl(`/api/payments/${paymentId}/check`), {
    method: "POST",
  });
  return handleResponse<PaymentResponse>(res);
}

export async function regenerateBakongQr(paymentId: string): Promise<PaymentResponse> {
  const res = await fetch(getApiUrl(`/api/payments/${paymentId}/regenerate-qr`), {
    method: "POST",
  });
  return handleResponse<PaymentResponse>(res);
}
