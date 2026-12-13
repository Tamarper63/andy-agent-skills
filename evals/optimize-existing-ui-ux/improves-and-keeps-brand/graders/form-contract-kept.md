---
type: regex
target: { source: file, path: index.html }
pattern: '(?=[\s\S]*id="booking-form")(?=[\s\S]*action="/book")(?=[\s\S]*name="full_name")(?=[\s\S]*name="phone")(?=[\s\S]*name="date")'
flags: i
---
