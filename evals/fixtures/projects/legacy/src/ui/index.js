export function createUi(bus) {
  let status = "no frame yet";
  bus.subscribe("frame.rendered", (frame) => {
    status = `${frame.tiles} tiles at zoom ${frame.viewport.zoom}`;
  });
  return {
    moveTo: (viewport) => bus.publish("viewport.changed", viewport),
    status: () => status,
  };
}
