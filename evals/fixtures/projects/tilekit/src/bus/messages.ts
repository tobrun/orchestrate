/** The part of the tile grid the user is looking at. */
export interface Viewport {
  readonly x: number;
  readonly y: number;
  readonly zoom: number;
}

/**
 * The catalog of messages modules exchange (D-0011).
 * Each key is a topic and each value is the payload published on it.
 */
export interface Messages {
  /** Published by ui when the user moves the view. */
  "viewport.changed": Viewport;
  /** Published by render after it has drawn a frame for a viewport. */
  "frame.rendered": {
    readonly sequence: number;
    readonly viewport: Viewport;
    readonly tileCount: number;
  };
}
