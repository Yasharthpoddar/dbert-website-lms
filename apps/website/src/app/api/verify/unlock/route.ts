// Historical receipts remain available for reconciliation. New credentials are included with Fellowship.
export function POST() {
  return Response.json({
    success: false,
    error: 'Standalone credential verification fees have been discontinued.',
  }, { status: 410 });
}
