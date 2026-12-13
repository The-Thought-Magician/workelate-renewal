# apr-01-policy-latest-wins

Several policies; the latest by time wins, and a policy recorded after the question is ignored.
- `a`: Latest policy at 14:00 is p_new (300 bps); the rate is 500 bps so over_limit is true. 'Use the latest room policy. Compare the exact increase rate with max_bps.'
- `b`: At 15:20 the 15:00 policy is available and latest (9000 bps / 99,000,000), so over_limit false. 'Read only records available by question time.' Reminder time 15:15 has passed but is still reported with create.
