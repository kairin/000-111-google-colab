# Private dataset plan

Data owns a Python dataset package isolated from concurrent storage work. Start after 001 baseline, 002 acceptance and independent planning review. Use synthetic images, a temporary SQLite journal and an injected private object store. Test each story against its [interface](contracts/interface.md). Stop affected tasks and alert the coordinator on contract drift, missing authority or failed acceptance.

## Constitution review
I and II require isolated storage, verified copies and no remote credentials. III and IV require method pins, reversible transforms and retained lineage. V requires recoverable receipts independent of browser and runtime state. No hosted calls, training or publication.

## Integration
Reuse 001 T030/T035/T041 file identity, delivery and recovery interfaces through adapters. Keep launch in 004. Supply 007 with frozen source identities, expected artifact ledger, method registration and decision import. The fake store permits development alongside 003.
