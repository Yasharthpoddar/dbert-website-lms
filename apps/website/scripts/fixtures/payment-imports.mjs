// Resolve the website alias for Node's offline runner. Only the database and provider are replaced.
export function resolve(specifier, context, nextResolve) {
  if (specifier === '@/lib/db' || specifier === '@/lib/razorpay') {
    return { url: new URL('./payment-adapters.mjs', import.meta.url).href, shortCircuit: true };
  }
  if (specifier.startsWith('@/')) {
    const url = new URL('../../src/' + specifier.slice(2) + '.ts', import.meta.url);
    return { url: url.href, shortCircuit: true };
  }
  return nextResolve(specifier, context);
}
