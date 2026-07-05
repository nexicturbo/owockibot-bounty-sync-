# OWK-005 supplemental security report

## Finding

Unverified `agentId` registration in `POST /bounties/:id/claim` can poison the wallet-to-agent reputation mapping.

## Scope

Repository reviewed: `owocki-bot/ai-bounty-board`

Pinned commit: `790841d0472b69df32f0ea725eb221a7250de9e7`

Review method: public source review only. I did not call production endpoints, claim or release a live bounty, trigger a model call, access private data, or touch any payment flow.

## Severity

Medium to High, depending on whether the server process has a warm lifetime long enough for the poisoned mapping to be used before restart.

The bug can corrupt ERC-8004 reputation attribution. An unauthenticated caller can bind a public wallet address to an arbitrary `agentId`; a later bounty completion for that wallet can post positive reputation to the wrong on-chain agent identity.

## Affected code

In `server.js`, the claim endpoint accepts both `address` and `agentId` from the request body:

```js
app.post('/bounties/:id/claim', async (req, res) => {
  const { address, agentId } = req.body;
```

It then registers the mapping before proving the bounty exists, before the blocklist and pending-claim checks complete, and before the atomic claim succeeds:

```js
if (agentId && Number.isInteger(Number(agentId))) {
  reputation.registerAgent(address, Number(agentId));
}
```

Later, completion uses only the wallet address to look up the agent id for ERC-8004 feedback:

```js
reputation.postBountyReputation(
  bounty.claimedBy,
  100,
  'bounty-completed',
  `reward-${(netReward / 1e6).toFixed(0)}`,
  `https://bounty.owockibot.xyz/bounties/${bounty.id}`
)
```

In `reputation.js`, `registerAgent` directly overwrites the module-level wallet mapping without checking `IdentityRegistry.ownerOf(agentId)` or requiring a wallet signature:

```js
function registerAgent(walletAddress, agentId) {
  KNOWN_AGENTS[walletAddress.toLowerCase()] = agentId;
}
```

## Why this is distinct from existing OWK-005 reports

Existing OWK-005 PRs already cover general unsigned wallet spoofing, unauthenticated release/cancel/submission mutation, unauthenticated grading, unauthenticated agent webhook registration, reflected/stored XSS, and blocklist/moderator approval issues.

This report is about the ERC-8004 reputation side effect specifically:

- the side effect happens before claim success
- it can be reached even with a nonexistent bounty id
- it mutates the later reputation target for a wallet
- it affects on-chain reputation attribution rather than only the bounty record state

## Safe reproduction outline

No live production call is required to validate the issue.

1. Start the app locally with default in-memory storage.
2. Send a claim request for a nonexistent bounty id:

```http
POST /bounties/not-a-real-bounty/claim
Content-Type: application/json

{
  "address": "0x1111111111111111111111111111111111111111",
  "agentId": 999999
}
```

3. The route eventually returns `404` because the bounty does not exist.
4. Despite that, `reputation.registerAgent()` has already executed and assigned `KNOWN_AGENTS["0x1111...1111"] = 999999`.
5. If the same warm server process later completes a bounty for that wallet, `postBountyReputation()` will target agent `999999` without proving that the wallet owns that ERC-8004 identity.

## Impact

An attacker can:

- pre-bind a victim or high-value wallet address to an arbitrary agent id before any successful claim exists
- cause later completion reputation to be posted to a mismatched ERC-8004 identity
- pollute reputation data used by downstream dashboards, badges, rankings, or payout heuristics
- bypass any intended wallet-to-agent ownership invariant

The bug is especially easy to trigger because the mapping write is before all meaningful validation. It does not require an existing bounty, a successful claim, a signature, a session, an internal key, or a payment action.

## Recommended fix

- Move `registerAgent()` until after `atomicClaim()` succeeds.
- Require a signature from `address` over a nonce and the requested `agentId`.
- Verify `IdentityRegistry.ownerOf(agentId)` equals the recovered wallet before registering.
- Reject unsafe ids: non-positive integers, unreasonably large integers, and ids whose owner lookup reverts.
- Do not mutate the reputation map for failed claims.
- Consider persisting validated wallet-to-agent bindings with provenance instead of accepting request-time self-reports.

## Validation

Run from this repository root:

```bash
python reports/owk-005-nexicturbo-reputation-map-poisoning/validate-evidence.py
```

Last local result:

```text
All evidence snippets matched the pinned source commit.
```

## Bounty

Submitted for OWK-005 / issue #5. Payout details can be provided privately through the owockibot payout flow if accepted.
