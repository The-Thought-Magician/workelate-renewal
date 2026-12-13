# apr-05-later-signoff-replaces

Latest sign-off per officer wins as the clock moves.
- `a`: VP exception (allowed below limit) and finance cleared: cleared true. 'Otherwise approved or exception works.'
- `b`: AMBIGUOUS: finance's latest vote is a 'hold'. Reading 1 (used): return the latest sign-off id (f2) and cleared=false. Reading 2: return null because no valid vote. GUIDE says 'find the latest sign-off by each officer ... Return sign-off IDs, or null', which names no filter by decision.
- `c`: VP's later 'approved' replaces the earlier exception; finance's later 'cleared' replaces the hold: cleared true.
