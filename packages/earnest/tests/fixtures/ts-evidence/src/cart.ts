// Checkout cart totals.

export function label(name: string): string {
  return name.trim().toUpperCase();
}

// [impl->req~cart-total~1]
export function total(prices: number[]): number {
  return prices.reduce((sum, price) => sum + price, 0);
}

// [impl->req~free-shipping~1]
export function freeShipping(amount: number): boolean {
  return amount >= 50;
}
