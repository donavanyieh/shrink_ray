export function price(cents, member) {
  if (cents < 0) throw new RangeError("negative price");
  const payable = member ? Math.floor(cents * 0.9) : cents;
  return payable;
}
