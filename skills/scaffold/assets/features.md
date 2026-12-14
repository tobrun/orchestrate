# Features

The product as its user sees it: one row per thing a user can do, and the journey that exercises it.
Plans cite features by these names, and the product driver runs journeys by these names, so agents and people share one vocabulary.

A feature is `planned` until the slice that builds it adds its journey to the driver and sets it to `built`.
The driver lists and runs only `built` journeys, plus `smoke`, which starts the product and is not a feature.

Run a journey with `<driver command> <journey>`; list them with `<driver command> --list`.

| Feature | Journey | Status | What the user can do |
|---|---|---|---|
| <feature name> | <journey-name> | planned | <the outcome, from the user's point of view> |
