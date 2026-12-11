import { tileCount } from "../render/index.js";

export function previewLabel(zoom) {
  return `preview: ${tileCount(zoom)} tiles`;
}
