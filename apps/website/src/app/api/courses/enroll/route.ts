import {
  courseClaimTerms,
  PaymentClaimSubmissionError,
  submitEnrollmentPaymentClaim,
} from '@/lib/enrollment-payment-claim';

export async function POST(request: Request) {
  try {
    const body = await request.json().catch(() => null);
    const { paymentType, amount } = courseClaimTerms(body);
    const receipt = await submitEnrollmentPaymentClaim(body, paymentType, amount);
    return Response.json({
      ...receipt,
      redirectUrl: 'https://lms.dbert.in/portal/payment-claims',
      message: receipt.claimStatus === 'pending'
        ? 'Your payment claim is pending verification.'
        : 'This payment claim has already been reviewed.',
    }, { status: receipt.alreadySubmitted ? 200 : 201 });
  } catch (error) {
    if (error instanceof PaymentClaimSubmissionError) {
      return Response.json({ success: false, error: error.message }, { status: error.status });
    }
    return Response.json({
      success: false,
      error: 'Payment submission is temporarily unavailable. Please try again shortly.',
    }, { status: 503 });
  }
}
