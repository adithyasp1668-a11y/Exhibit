# Test run of the real CustomWorks checkout

[`customworks-checkout.json`](../../../faults/recordings/customworks-checkout.json) is a recording of a test run. It is **not** traffic of the live shop.

| Real | Replaced or added by the test |
|---|---|
| The routes, validation and store of CustomWorks at the commit named in the file, with their SQL | Postgres runs in memory (PGlite) |
| Every answer, status, response time and order number | Shoppers are a script. Every 10th one changes the cart, and every 15th one types the PIN code with a space |
| The wrong orders: the code returns the earlier order when the cart changes | Sign-in, Razorpay and email are stand-ins |
| | Log lines are written from the recorded requests. The `order check failed` line compares the requested quantity with the saved order |

[The replay](../../../simulator/recorded.py) moves the times to now and repeats the run. Exhibit labels it "Practice data".

Record again with an installed CustomWorks backend and `@electric-sql/pglite` next to the script:

```bash
node integration/customworks/recording/record.js ../CustomWorks/backend 300 "$(git -C ../CustomWorks rev-parse HEAD)" > faults/recordings/customworks-checkout.json
```
