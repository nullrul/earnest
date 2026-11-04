import { freeShipping, label, total } from "../src/cart";

// [utest->req~cart-total~1]
test("total adds the prices", () => {
  expect(total([10, 5])).toBe(15);
  expect(total([])).toBe(0);
});

// [utest->req~free-shipping~1]
test("free shipping from fifty", () => {
  expect(freeShipping(100)).toBe(true);
  expect(freeShipping(10)).toBe(false);
});

test("label runs", () => {
  expect(typeof label(" a ")).toBe("string");
});
