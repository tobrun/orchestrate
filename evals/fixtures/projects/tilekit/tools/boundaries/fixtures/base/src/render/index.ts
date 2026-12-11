import { enqueue } from "../bus/index.ts";

export interface Frame {
  id: number;
}

export function draw(): string {
  return enqueue("frame");
}
