import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { courseClaimTerms, submitEnrollmentPaymentClaim } from '../src/lib/enrollment-payment-claim.ts';

const input = {
  fullName: 'Sample Student',
  email: 'learner@example.test',
  phone: '1111111111',
  domain: 'Data Analyst',
  utrNumber: 'demo00000001',
};

test('uses the LMS receipt and never labels a pending claim as verified', async (t) => {
  const previousEndpoint = process.env.INTERNAL_LMS_SYNC_URL;
  const previousSecret = process.env.INTERNAL_SYNC_SECRET;
  process.env.INTERNAL_LMS_SYNC_URL = 'https://offline.test/claim';
  process.env.INTERNAL_SYNC_SECRET = 'test-placeholder';
  t.after(() => {
    if (previousEndpoint === undefined) delete process.env.INTERNAL_LMS_SYNC_URL;
    else process.env.INTERNAL_LMS_SYNC_URL = previousEndpoint;
    if (previousSecret === undefined) delete process.env.INTERNAL_SYNC_SECRET;
    else process.env.INTERNAL_SYNC_SECRET = previousSecret;
  });

  const fetchFixture = t.mock.method(globalThis, 'fetch', async (url, opts) => {
    assert.equal(url, 'https://offline.test/claim');
    assert.equal(opts.method, 'POST');
    assert.equal(opts.redirect, 'error');
    const claim = JSON.parse(opts.body);
    assert.equal(claim.utr, 'DEMO00000001');
    assert.equal(claim.amount, 1500);
    assert.equal(claim.payment_type, 'balance');
    return Response.json({
      status: 'success',
      submission_id: 'canonical-receipt',
      submitted_at: '2026-01-01 01:02:03',
      claim_status: 'pending',
      amount: 1500,
      duplicate: true,
    });
  });
  const receipt = await submitEnrollmentPaymentClaim(input, 'balance', 1500);
  assert.equal(receipt.submissionId, 'canonical-receipt');
  assert.equal(receipt.claimStatus, 'pending');
  assert.equal(receipt.alreadySubmitted, true);

  fetchFixture.mock.mockImplementation(async () => Response.json({ status: 'error' }, { status: 503 }));
  await assert.rejects(
    submitEnrollmentPaymentClaim(input, 'balance', 1500),
    { status: 503, message: /Retry with the same transaction reference/ },
  );
  assert.equal(fetchFixture.mock.callCount(), 2);
  await assert.rejects(submitEnrollmentPaymentClaim([], 'balance', 1500), { status: 400 });
  assert.equal(fetchFixture.mock.callCount(), 2);
});

test('course fees and Fellowship payment plans resolve on the server before claim intake', () => {
  for (const [body, type, amount] of [
    [{ programType: 'launchpad' }, 'launchpad', 7999],
    [{ programType: 'accelerate' }, 'accelerate', 4999],
    [{ programType: 'fellowship', paymentPlan: 'full' }, 'paid_program', 1999],
    [{ programType: 'fellowship', amountInr: '1999' }, 'paid_program', 1999],
    [{ programType: 'fellowship', paymentPlan: 'deposit' }, 'deposit', 499],
    [{}, 'deposit', 499],
  ]) {
    assert.deepEqual(courseClaimTerms(body), { paymentType: type, amount });
  }
  for (const body of [
    { programType: 'launchpad', amountInr: 499 }, { programType: 'accelerate', amountInr: 1999 },
    { programType: 'fellowship', paymentPlan: 'full', amountInr: 499 },
    { programType: 'other', amountInr: 499 }, { programType: 'fellowship', amountInr: [1999] },
  ]) {
    assert.throws(() => courseClaimTerms(body), { status: 400 });
  }
});

test('invalid or masked contact details and retired credential fees never reach the LMS', async (t) => {
  const send = t.mock.method(globalThis, 'fetch', () => { throw new Error('Unexpected outbound request'); });
  await assert.rejects(submitEnrollmentPaymentClaim({ ...input, email: 'l***@example.test' }, 'deposit', 499), { status: 400 });
  await assert.rejects(submitEnrollmentPaymentClaim({ ...input, phone: '***1234567890' }, 'balance', 1500), { status: 400 });
  const { POST: retiredVerification } = await import('../src/app/api/verify/unlock/route.ts');
  assert.equal(retiredVerification().status, 410);
  assert.equal(send.mock.callCount(), 0);
});

test('catalogue specializations and internship landing pages prefill a selectable LMS track', async () => {
  const { ENROLLMENT_TRACKS, enrollmentTrack } = await import('../src/lib/enrollment-tracks.ts');
  for (const canonical of ENROLLMENT_TRACKS) assert.equal(enrollmentTrack(canonical), canonical);
  for (const [title, expected] of [
    ['AI Agent & LLM Systems', 'AI Agent Development'], ['machine-learning', 'AI Agent Development'],
    ['Data Analytics & Corporate BI', 'Data Analyst'], ['devops-cloud', 'DevOps & Cloud'],
    ['Full Stack Web Development', 'Full Stack Development'], ['ui-ux-design', 'UI/UX Design'],
    ['Mobile App Development (Flutter)', 'Mobile App Development'], ['unknown track', ''],
  ]) assert.equal(enrollmentTrack(title), expected);
});

test('manual enrollment routes record only a canonical pending receipt with authoritative product and amount', async (t) => {
  const { register } = await import('node:module');
  register('./fixtures/payment-imports.mjs', import.meta.url);
  const { POST: enroll } = await import('../src/app/api/courses/enroll/route.ts');
  const { POST: balance } = await import('../src/app/api/enroll/balance/route.ts');
  for (const [key, value] of Object.entries({
    INTERNAL_LMS_SYNC_URL: 'https://offline.test/claims', INTERNAL_SYNC_SECRET: 'offline',
  })) {
    const prior = process.env[key];
    process.env[key] = value;
    t.after(() => {
      if (prior == null) delete process.env[key];
      else process.env[key] = prior;
    });
  }
  const recorded = new Map();
  const fetch = t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, 'https://offline.test/claims');
    assert.equal(options.headers['X-DBERT-Internal-Secret'], 'offline');
    const claim = JSON.parse(options.body);
    const prior = recorded.get(claim.utr);
    if (prior && (prior.email !== claim.email || prior.payment_type !== claim.payment_type)) {
      return Response.json({}, { status: 409 });
    }
    recorded.set(claim.utr, prior || claim);
    return Response.json({
      status: 'success', claim_status: 'pending', submission_id: (prior || claim).submission_id,
      submitted_at: '2026-01-01', amount: claim.amount, duplicate: Boolean(prior),
    });
  });
  const request = fields => new Request('https://website.test/claim', {
    method: 'POST', body: JSON.stringify({ ...input, ...fields }),
  });
  for (const [route, form, type, amount] of [
    [enroll, { programType: 'launchpad' }, 'launchpad', 7999],
    [enroll, { programType: 'accelerate' }, 'accelerate', 4999],
    [enroll, { programType: 'fellowship', paymentPlan: 'full' }, 'paid_program', 1999],
    [enroll, { programType: 'fellowship', paymentPlan: 'deposit' }, 'deposit', 499],
    [balance, { rejoin: true }, 'balance', 1500],
  ]) {
    const utr = 'UTR0000' + amount;
    const validForm = { ...form, utrNumber: utr };
    const first = await route(request(validForm));
    assert.equal(first.status, 201);
    const receipt = await first.json();
    assert.equal(receipt.claimStatus, 'pending');
    assert.equal(receipt.amount, amount);
    assert.equal(recorded.get(utr).payment_type, type);
    assert.equal(recorded.get(utr).rejoin, type === 'balance');
    const duplicate = await route(request(validForm));
    assert.equal(duplicate.status, 200);
    assert.equal((await duplicate.json()).submissionId, receipt.submissionId);
    assert.equal((await route(request({ ...validForm, email: 'second@example.test' }))).status, 409);
  }
  const outbound = fetch.mock.callCount();
  assert.equal((await balance(request({ amount: 499 }))).status, 400);
  assert.equal((await enroll(request({ programType: 'launchpad', amountInr: 1999 }))).status, 400);
  assert.equal(fetch.mock.callCount(), outbound);
});
