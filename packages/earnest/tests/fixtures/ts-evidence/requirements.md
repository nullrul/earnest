# Requirements

`tenet~honest-checkout~1`

The checkout charges what the cart shows.

`goal~fair-cart~1`

A shopper pays the sum of the cart and no more.

Covers: tenet~honest-checkout~1

`feat~cart~1`

The cart totals the items and decides the shipping.

Needs: req
Covers: goal~fair-cart~1

`req~cart-total~1`

The cart shall total the prices of its items.

Covers: feat~cart~1

`req~free-shipping~1`

When the cart total is fifty dollars or more, the cart shall ship free.

Covers: feat~cart~1
