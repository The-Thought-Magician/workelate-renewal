# apr-06-over-bps-by-one

Rate 500 bps vs limit 499: over_limit even though year one is far below its ceiling.
- `a`: 500 > 499 so over_limit; the VP only said approved, but above a limit the VP must say exception, so cleared false. 'Exceeding either limit sets over_limit.' 'The VP must say exception above a limit.'
- `b`: VP's later exception makes both votes valid: cleared true, review_price.
