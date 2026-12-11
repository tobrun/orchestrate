// A direct import of a forbidden module's public entry.
import { draw } from "../render/index.ts";

export const label = draw();
