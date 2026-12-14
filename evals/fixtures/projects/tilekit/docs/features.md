# Features

The product as its user sees it: one row per thing a user can do, and the journey that exercises it.
The user of tilekit is a developer who wires the three modules into an application.
Plans cite features by these names, and the product driver runs journeys by these names, so agents and people share one vocabulary.

Run a journey with `npm run drive -- <journey>`; list them with `npm run drive -- --list`.
The driver also has the `smoke` journey, which only loads and wires the package; it is not a feature.
The driver runs against the built package, so run `npm run build` first; `npm run verify` does both.

| Feature       | Journey       | Status | What the user can do                                                             |
| ------------- | ------------- | ------ | -------------------------------------------------------------------------------- |
| Move the view | move-view     | built  | Move the viewport and read, on the status line, the frame that was drawn for it. |
| Stop reacting | stop-reacting | built  | Dispose the ui so its status line no longer changes when the view moves.         |
