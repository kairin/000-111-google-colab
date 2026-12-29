# Decisions

Existing inventory and staging support temporary promotion and reader protection. Extend them so profile changes cannot reuse a prior receipt. A deletion mirror risks unrelated assets. Copy only changed objects and verify with a fresh read.

Use deterministic small-source bundles and separate weights as the initial candidate. Selection requires the four matched arms in [the benchmark protocol](../../docs/colab-execution-plan.md#measure-before-choosing-a-faster-path), three cold and three warm trials each, equivalent validated results, recovery and nonzero accepted outputs. Synthetic transfer counters alone cannot select a winner.
