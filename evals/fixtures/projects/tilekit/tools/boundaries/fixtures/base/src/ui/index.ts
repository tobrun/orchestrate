import { enqueue } from "../bus/index.ts";

export function click(): string {
  return enqueue("click");
}
