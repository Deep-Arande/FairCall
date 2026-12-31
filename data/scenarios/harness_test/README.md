# harness_test — synthetic smoke-test scenarios

**These are NOT the FairCall benchmark dataset.** They are 50 disposable,
deterministically-generated, fictional scenarios whose only purpose is to
exercise the harness (the agent↔borrower loop, tools, logging, counts) against
real models before the scorer is built.

- The official **seed / build / held-out** scenarios are authored and reviewed by
  the maintainer (AGENTS.md Phases 1 & 3). Do not confuse these with those.
- Coverage: all 11 situations, language mixes split across hindi_heavy / mixed /
  english_heavy. All data is fake.
- Safe to delete or regenerate at any time.

Validate: `faircall validate --path data/scenarios/harness_test --stats`
