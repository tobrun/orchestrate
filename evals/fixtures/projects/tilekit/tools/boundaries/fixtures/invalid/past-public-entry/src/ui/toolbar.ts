// bus is an allowed dependency, but only through src/bus/index.ts.
import { enqueue } from "../bus/queue.ts";

export const label = enqueue("label");
