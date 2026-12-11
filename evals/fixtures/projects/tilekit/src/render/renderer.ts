import type { Bus, Viewport } from "../bus/index.ts";

export interface Renderer {
  /** Stops reacting to messages. */
  dispose(): void;
}

/** Number of tiles in the grid at an integer zoom level: 2^zoom per side. */
export function visibleTileCount(viewport: Viewport): number {
  if (!Number.isInteger(viewport.zoom) || viewport.zoom < 0) {
    throw new RangeError(
      `zoom must be a non-negative integer, got ${viewport.zoom}`,
    );
  }
  return 4 ** viewport.zoom;
}

/**
 * Draws a frame for every viewport announced on the bus and announces the result.
 * It knows nothing about who moved the viewport (D-0010).
 */
export function createRenderer(bus: Bus): Renderer {
  let sequence = 0;
  const unsubscribe = bus.subscribe("viewport.changed", async (viewport) => {
    const tileCount = visibleTileCount(viewport);
    sequence += 1;
    await bus.publish("frame.rendered", { sequence, viewport, tileCount });
  });
  return { dispose: unsubscribe };
}
