import type { Bus, Viewport } from "../bus/index.ts";

export interface Ui {
  /**
   * Announces that the user moved the view.
   * Resolves once every subscriber has finished reacting to the move.
   */
  moveTo(viewport: Viewport): Promise<void>;
  /** The status line currently shown to the user. */
  status(): string;
  /** Stops reacting to messages. */
  dispose(): void;
}

/**
 * Turns user input into bus messages and shows what comes back.
 * It knows nothing about who draws the frames (D-0010).
 */
export function createUi(bus: Bus): Ui {
  let status = "no frame yet";
  const unsubscribe = bus.subscribe("frame.rendered", (frame) => {
    status = `frame ${frame.sequence}: ${frame.tileCount} tile(s) at zoom ${frame.viewport.zoom}`;
  });
  return {
    moveTo: (viewport) => bus.publish("viewport.changed", viewport),
    status: () => status,
    dispose: unsubscribe,
  };
}
