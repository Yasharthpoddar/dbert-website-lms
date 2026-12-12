import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import {
  matchesPaymentSignature,
  signWebsitePayment,
  validateWebsiteCapture,
  websiteProgramAmount,
  websiteReceiptPayload,
} from '../src/lib/website-payment-contract.ts';

const expected = {
  id: 'inquiry-test', email: 'buyer@example.test', amount: 150000,
  status: 'payment_pending', razorpayOrderId: 'order_test', razorpayPaymentId: null,
};
const capture = {
  id: 'pay_test', order_id: 'order_test', amount: 150000,
  currency: 'INR', status: 'captured',
};

test('amounts are selected by exact recognized program names', () => {
  assert.equal(websiteProgramAmount('Incubation Balance 1500'), 150000);
  assert.equal(websiteProgramAmount('Course'), 0);
  assert.equal(websiteProgramAmount(''), 0);
  assert.equal(websiteProgramAmount('__proto__'), 0);
});

test('checkout proof is scoped to the order and original buyer', () => {
  const secret = 'offline-test';
  const payload = websiteReceiptPayload(expected);
  const proof = signWebsitePayment(payload, secret);
  assert.equal(matchesPaymentSignature(payload, proof, secret), true);
  assert.equal(matchesPaymentSignature(payload, 'short', secret), false);
  assert.equal(matchesPaymentSignature(websiteReceiptPayload({ ...expected, email: 'other@example.test' }), proof, secret), false);
  assert.equal(matchesPaymentSignature(websiteReceiptPayload({ ...expected, id: 'inquiry-other' }), proof, secret), false);
});

test('the gateway capture must match the persisted order, amount, currency, and status', () => {
  assert.doesNotThrow(() => validateWebsiteCapture(expected, capture.id, capture));
  for (const override of [
    { order_id: 'order_other' }, { amount: 49900 }, { currency: 'USD' }, { status: 'authorized' },
  ]) {
    assert.throws(() => validateWebsiteCapture(expected, capture.id, { ...capture, ...override }), { status: 409 });
  }
});

test('published full fees and split installments map to distinct Razorpay amounts', () => {
  for (const [program, paise] of Object.entries({
    launchpad: 799900, accelerate: 499900, fellowship: 199900,
    incubation_full_1999: 199900, caution_deposit: 49900,
    incubation_balance_1500: 150000,
  })) {
    assert.equal(websiteProgramAmount(program), paise, program);
  }
  assert.equal(websiteProgramAmount('DBERT Accelerate'), 499900);
  assert.equal(websiteProgramAmount('fellowship other'), 0);
  assert.equal(websiteProgramAmount('certification_verification'), 0);
});

test('browser and webhook settle the persisted order once after matching its captured terms', async (t) => {
  const { register } = await import('node:module');
  register('./fixtures/payment-imports.mjs', import.meta.url);
  const { razorpay, enrollmentInquiry } = await import('./fixtures/payment-adapters.mjs');
  const { POST: create } = await import('../src/app/api/payments/create-order/route.ts');
  const { POST: verify } = await import('../src/app/api/payments/verify/route.ts');
  const { POST: webhook } = await import('../src/app/api/payments/webhook/route.ts');
  const env = { RAZORPAY_KEY_ID: 'offline-id', RAZORPAY_KEY_SECRET: 'offline-secret', RAZORPAY_WEBHOOK_SECRET: 'offline-hook' };
  for (const [key, value] of Object.entries(env)) {
    const previous = process.env[key];
    process.env[key] = value;
    t.after(() => {
      if (previous == null) delete process.env[key];
      else process.env[key] = previous;
    });
  }
  const post = (body, headers = {}) => new Request('https://website.test/pay', {
    method: 'POST', headers, body: JSON.stringify(body),
  });
  const buyer = { programName: 'launchpad', name: 'Buyer', email: 'buyer@example.test', phone: '1234567890' };
  const capture = { id: 'pay_fixture', order_id: 'order_fixture', amount: 799900, currency: 'INR', status: 'captured' };
  let saved;
  let settlements = 0;
  razorpay.orders.create = t.mock.fn(async ({ amount, currency }) => ({ id: capture.order_id, amount, currency }));
  razorpay.payments.fetch = t.mock.fn(async () => ({ ...capture }));
  enrollmentInquiry.create = async ({ data }) => {
    saved = { ...data, id: 'inquiry_fixture', razorpayPaymentId: null };
    return { ...saved };
  };
  enrollmentInquiry.findMany = async ({ where }) => where.razorpayOrderId === saved.razorpayOrderId ? [{ ...saved }] : [];
  enrollmentInquiry.findUnique = async ({ where }) => where.id === saved.id ? { ...saved } : null;
  enrollmentInquiry.updateMany = async ({ where, data }) => {
    const matches = where.id === saved.id && where.amount === saved.amount
      && where.razorpayOrderId === saved.razorpayOrderId && where.razorpayPaymentId === saved.razorpayPaymentId
      && where.status.in.includes(saved.status);
    if (!matches) return { count: 0 };
    Object.assign(saved, data);
    settlements++;
    return { count: 1 };
  };

  for (const bad of [{ amount: 49900 }, { amount: [799900] }, { programName: 'unknown' },
    { email: 'b***@example.test' }, { phone: '**1234567890' }]) {
    assert.equal((await create(post({ ...buyer, ...bad }))).status, 400);
  }
  assert.equal(razorpay.orders.create.mock.callCount(), 0);
  const created = await create(post(buyer));
  assert.equal(created.status, 201);
  const receipt = await created.json();
  assert.equal(receipt.amount, 799900);
  assert.equal(saved.amount, 799900);
  assert.equal(saved.status, 'payment_pending');
  const callback = {
    razorpay_order_id: capture.order_id, razorpay_payment_id: capture.id,
    razorpay_signature: signWebsitePayment(capture.order_id + '|' + capture.id, env.RAZORPAY_KEY_SECRET),
    checkoutToken: receipt.checkoutToken,
  };
  assert.equal((await verify(post({ ...callback, razorpay_signature: '0'.repeat(64) }))).status, 400);
  assert.equal((await verify(post({ ...callback, checkoutToken: '0'.repeat(64) }))).status, 403);
  assert.equal(razorpay.payments.fetch.mock.callCount(), 0);
  const event = payment => ({ event: 'payment.captured', payload: { payment: { entity: payment } } });
  const signedEvent = body => post(body, {
    'x-razorpay-signature': signWebsitePayment(JSON.stringify(body), env.RAZORPAY_WEBHOOK_SECRET),
  });
  assert.equal((await webhook(post(event(capture)))).status, 400);
  assert.equal((await webhook(signedEvent(event({ ...capture, amount: 49900 })))).status, 409);
  assert.equal(settlements, 0);
  const [browser, hook] = await Promise.all([verify(post(callback)), webhook(signedEvent(event(capture)))]);
  assert.equal(browser.status, 200);
  assert.equal(hook.status, 200);
  assert.equal(saved.status, 'paid');
  assert.equal(saved.razorpayPaymentId, capture.id);
  assert.equal((await verify(post(callback))).status, 200);
  assert.equal((await webhook(signedEvent(event(capture)))).status, 200);
  assert.equal((await webhook(signedEvent(event({ ...capture, id: 'pay_other' })))).status, 409);
  assert.equal(settlements, 1);
});
