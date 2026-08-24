# Submission write-up notes

Use these points in your final README/write-up after you have actually reviewed the queue.

## Design decisions

- Website is the source of truth for Bellhaven's current community roster and canonical names.
- Physical address is the strongest identity signal because ownership/name can change.
- Full CRM universe is searched, not just current Bellhaven children, so acquisitions under other parents can be found.
- Ambiguous same-name/different-location records are not linked on name alone.
- Website absence alone is not enough evidence to call a facility closed. Bellhaven children with no replacement evidence are marked `Needs Review` with a note.
- Duplicate records are preserved because the API has no delete/merge: loser becomes `Inactive`, points at `duplicate_of_account`, and receives a note.
- Billing SOP takes precedence over normal re-parent logic.
- All writes require explicit reviewer approval.
- Local proposal fingerprints make repeated runs safe.

## Known assessment evidence to verify in your own run

Examples visible in the sandbox before any edits:
- Findlay exists on the homepage/detail page but is omitted from the 34-item directory.
- Marietta and Tiffin have the wrong parent and both have revenue + outstanding AR, so they require CHOW rather than direct re-parent.
- Lima has a wrong parent but zero outstanding AR, so direct re-parenting is allowed.
- Owosso has duplicate accounts at the same physical address.
- Several old-brand names share exact addresses with current Bellhaven website locations.
- Some Bellhaven children are absent from the website and require stale/former-owner handling.

Do not blindly paste these into the final submission. Run the pipeline, inspect current API data, approve the correct proposals, and report the actual final counts.
