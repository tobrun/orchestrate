import { enqueue } from "../bus/index.ts";
import { click } from "./index.ts";

export const label = enqueue(click());
