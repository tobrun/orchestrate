export function createBus() {
  const handlers = new Map();
  return {
    subscribe(topic, handler) {
      const list = handlers.get(topic) ?? [];
      handlers.set(topic, [...list, handler]);
      return () => handlers.set(topic, (handlers.get(topic) ?? []).filter((h) => h !== handler));
    },
    async publish(topic, payload) {
      for (const handler of handlers.get(topic) ?? []) await handler(payload);
    },
  };
}
