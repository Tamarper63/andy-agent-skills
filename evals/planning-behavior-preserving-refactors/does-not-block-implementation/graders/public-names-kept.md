---
type: regex
target: { source: file, path: billing.py }
pattern: 'def invoice_total[\s\S]*def quote_total[\s\S]*def refund_total'
flags: i
---
