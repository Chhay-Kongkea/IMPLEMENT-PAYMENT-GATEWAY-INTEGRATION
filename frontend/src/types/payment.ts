export type PaymentMethod = "BAKONG" | "STRIPE";
export type PaymentStatus = "PENDING" | "PAID" | "FAILED" | "EXPIRED";
export type StripeUIMode = "elements" | "embedded_page" | "form";
export type CurrencyCode = "USD" | "KHR";

export interface PaymentResponse {
  id: string;
  order_id: string;
  amount: string;
  currency: CurrencyCode;
  method: PaymentMethod;
  status: PaymentStatus;
  transaction_ref: string | null;
  description: string | null;
  bakong_account_id: string | null;
  khqr_string: string | null;
  khqr_md5: string | null;
  bakong_hash: string | null;
  bill_number: string | null;
  deeplink: string | null;
  qr_image_url: string | null;
  stripe_session_id: string | null;
  stripe_payment_intent_id: string | null;
  stripe_client_secret: string | null;
  stripe_ui_mode: StripeUIMode | null;
  failure_reason: string | null;
  expires_at: string | null;
  paid_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreatePaymentPayload {
  order_id: string;
  amount: number;
  currency: CurrencyCode;
  method: PaymentMethod;
  description?: string;
  customer_email?: string;
  ui_mode?: StripeUIMode;
  bill_number?: string;
  expiry_seconds?: number;
  generate_deeplink?: boolean;
}

export interface StripeConfigResponse {
  publishable_key: string;
  api_version: string;
  default_ui_mode: StripeUIMode;
  supported_ui_modes: StripeUIMode[];
}

export interface OrderSummaryData {
  orderId: string;
  description: string;
  amount: number;
  currency: CurrencyCode;
  items: { name: string; qty: number; price: number }[];
}
