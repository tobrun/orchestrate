export function tileCount(zoom) {
  return 4 ** zoom;
}

export function createRenderer(bus) {
  return bus.subscribe("viewport.changed", async (viewport) => {
    await bus.publish("frame.rendered", { viewport, tiles: tileCount(viewport.zoom) });
  });
}
