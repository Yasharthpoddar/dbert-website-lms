// Filled in by each test. An unconfigured call fails before any external service can be contacted.
export const razorpay = { orders: {}, payments: {} };
export const enrollmentInquiry = {};
export function getDb() {
  return { enrollmentInquiry };
}
