import { loadWebsiteOrder, reconcileWebsiteCapture } from '@/lib/website-payment-ledger';
import { matchesPaymentSignature, WebsitePaymentError } from '@/lib/website-payment-contract';

export async function POST(request: Request) {
  const secret = process.env.RAZORPAY_WEBHOOK_SECRET?.trim();
  if (!secret) return Response.json({ error: 'The payment webhook is unavailable.' }, { status: 503 });

  const body = Buffer.from(await request.arrayBuffer());
  if (!matchesPaymentSignature(body, request.headers.get('x-razorpay-signature'), secret)) {
    return Response.json({ error: 'Invalid webhook signature.' }, { status: 400 });
  }
  let event;
  try {
    event = JSON.parse(body.toString('utf8'));
  } catch {
    return Response.json({ error: 'Invalid webhook payload.' }, { status: 400 });
  }
  if (!event || typeof event !== 'object' || Array.isArray(event)) {
    return Response.json({ error: 'Invalid webhook payload.' }, { status: 400 });
  }
  if (event.event !== 'payment.captured' && event.event !== 'order.paid') {
    return Response.json({ status: 'ignored' });
  }

  const capture = event.payload?.payment?.entity;
  if (!capture || typeof capture.id !== 'string' || typeof capture.order_id !== 'string') {
    return Response.json({ error: 'Captured payment details are missing.' }, { status: 400 });
  }

  try {
    const order = await loadWebsiteOrder(capture.order_id);
    await reconcileWebsiteCapture(order, capture.id, capture);
    return Response.json({ status: 'processed' });
  } catch (error) {
    if (error instanceof WebsitePaymentError && error.status === 404) {
      // Accounts can deliver events for portal purchases to the website webhook.
      return Response.json({ status: 'unmatched' });
    }
    if (error instanceof WebsitePaymentError) {
      return Response.json({ error: error.message }, { status: error.status });
    }
    return Response.json({ error: 'Payment could not be reconciled. Try again shortly.' }, { status: 503 });
  }
}
